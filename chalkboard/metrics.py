"""Read scalar history from local TensorBoard and W&B logs, without an SDK.

Only completed records advance the in-memory cursor. Keep this independent
of board state so a running trainer can append without creating board edits.
"""
from functools import lru_cache
import json
import os
from pathlib import Path
import stat
import struct
from sys import float_info
from threading import Lock
import zlib


MAX_FILE = 256 * 1024 * 1024
MAX_RECORD = 8 * 1024 * 1024
MAX_TAGS = 128
MAX_TAG_LENGTH = 256
MAX_POINTS = 4096
POINT_BUDGET = 65536


def valid_tag(tag):
    return (isinstance(tag, str) and 0 < len(tag) <= MAX_TAG_LENGTH
            and tag.isprintable() and bool(tag.strip()))


# Protobuf wire types used by tensorboard/compat/proto/{event,summary,tensor}
# and wandb/proto/wandb_internal. Skip unknown fields, never instantiate
# objects named by the file, and only descend into known message types.
def _varint(data, pos):
    # Field keys and small lengths are normally a single byte.
    if pos < len(data) and data[pos] < 128:
        return data[pos], pos + 1
    result = 0
    for shift in range(0, 64, 7):
        if pos >= len(data):
            break
        byte = data[pos]
        pos += 1
        result |= (byte & 127) << shift
        if byte < 128 and result < 1 << 64:
            return result, pos
    raise ValueError('Invalid protobuf integer.')


def _fields(data):
    if not isinstance(data, bytes):
        raise ValueError('Invalid protobuf message.')
    pos = 0
    while pos < len(data):
        key, pos = _varint(data, pos)
        number, wire = divmod(key, 8)
        if number == 0 or wire not in (0, 1, 2, 5):
            raise ValueError('Invalid protobuf field.')
        if wire == 0:
            value, pos = _varint(data, pos)
        elif wire == 2:
            size, pos = _varint(data, pos)
            if size > len(data) - pos:
                raise ValueError('Incomplete protobuf field.')
            value = data[pos:pos + size]
            pos += size
        else:
            value = struct.unpack_from('<d' if wire == 1 else '<f', data, pos)[0]
            pos += 8 if wire == 1 else 4
        if number <= 256:
            yield number, value


def _signed(value):
    return value - (1 << 64) if value >= 1 << 63 else value


def _finite(value):
    return type(value) in (int, float) and -float_info.max <= value <= float_info.max


# TensorFlow DataType -> (raw tensor_content format, repeated value field).
_DTYPES = {1: ('f', 5), 2: ('d', 6), 3: ('i', 7), 4: ('B', 7),
           5: ('h', 7), 6: ('b', 7), 9: ('q', 10), 17: ('H', 7),
           19: ('e', 13), 22: ('I', 16), 23: ('Q', 17)}


def _tensor_scalar(data):
    tensor = dict(_fields(data))
    dtype = tensor.get(1)
    if dtype not in _DTYPES or any(_fields(tensor.get(2, b''))):
        return None  # Only rank-zero numeric tensors.
    fmt, field = _DTYPES[dtype]
    value = tensor.get(4, tensor.get(field))
    if 4 in tensor or fmt in 'fd':
        if isinstance(value, bytes) and len(value) == struct.calcsize('<' + fmt):
            return struct.unpack('<' + fmt, value)[0]
        return value if isinstance(value, float) else None
    if isinstance(value, bytes):
        value, _ = _varint(value, 0)
    if isinstance(value, int):
        if fmt == 'e':
            return struct.unpack('<e', struct.pack('<H', value & 0xffff))[0]
        return _signed(value) if fmt in 'ihbq' else value


def _tensorboard(data):
    event = dict(_fields(data))
    step = _signed(event.get(2, 0))
    if not isinstance(step, int):
        raise ValueError('Invalid TensorBoard step.')
    for field, message in _fields(event.get(5, b'')):
        if field == 1:  # Summary.value
            item = dict(_fields(message))
            value = _tensor_scalar(item[8]) if 8 in item else item.get(2)
            if _finite(value):
                yield item.get(1, b'').decode(), step, value, event.get(1)


def _wandb_history(data):
    """Extract HistoryRecord only. Config, files, metadata and output stay private."""
    for field, message in _fields(data):
        if field != 2:
            continue
        row = {}
        for number, entry in _fields(message):
            if number == 2:  # HistoryStep.num is optional and defaults to 0.
                row.setdefault('_step', _signed(dict(_fields(entry)).get(1, 0)))
            if number != 1:
                continue
            parts = []
            value = None
            # v1 writes typed values. v0 uses value_json or both encodings.
            for key, raw in _fields(entry):
                if key in (1, 2):
                    parts.append(raw.decode())
                elif key == 5:  # sint64 uses zigzag encoding.
                    value = (raw >> 1) ^ -(raw & 1)
                elif key == 6:
                    value = raw
                elif key in (8, 16) and value is None:
                    value = json.loads(raw)
            if parts:
                row['/'.join(parts)] = value
        return row


def _scalars(row, prefix='', depth=0):
    for key, value in row.items():
        if key.startswith('_'):
            continue
        tag = prefix + key
        if _finite(value):
            yield tag, value
        elif isinstance(value, dict) and '_type' not in value and depth < 16:
            yield from _scalars(value, tag + '/', depth + 1)


# TFRecord uses masked CRC-32C (different polynomial from zlib.crc32).
def _crc_entry(n):
    for _ in range(8):
        n = (n >> 1) ^ (0x82F63B78 if n & 1 else 0)
    return n


_CRC_TABLE = tuple(map(_crc_entry, range(256)))


def _masked_crc(data):
    crc = 0xffffffff
    for byte in data:
        crc = (crc >> 8) ^ _CRC_TABLE[(crc ^ byte) & 255]
    crc ^= 0xffffffff
    return ((crc >> 15 | crc << 17) + 0xa282ead8) & 0xffffffff


def _exact(stream, length):
    data = stream.read(length)
    if len(data) != length:
        raise EOFError
    return data


def _event_record(stream, end):
    header = _exact(stream, 12)
    size, crc = struct.unpack('<QI', header)
    if crc != _masked_crc(header[:8]):
        raise ValueError('Invalid TensorBoard record header.')
    if size + 4 > end - stream.tell():
        raise EOFError
    if size > MAX_RECORD:
        stream.seek(size + 4, os.SEEK_CUR)
        return None
    data = _exact(stream, size)
    if struct.unpack('<I', _exact(stream, 4))[0] != _masked_crc(data):
        raise ValueError('Invalid TensorBoard record checksum.')
    return data


def _wandb_record(stream, end):
    # W&B's LevelDB variant stores fragments in 32 KiB blocks, including
    # the seven-byte file header in block zero. CRC covers type and payload.
    chunks = bytearray()
    first = True
    while True:
        remaining = 32768 - stream.tell() % 32768
        if remaining < 7:
            _exact(stream, remaining)
            remaining = 32768
        crc, length, kind = struct.unpack('<IHB', _exact(stream, 7))
        if length + 7 > remaining or kind not in ((1, 2) if first else (3, 4)):
            raise ValueError('Invalid W&B record fragment.')
        if stream.tell() + length > end:
            raise EOFError
        payload = _exact(stream, length)
        if zlib.crc32(bytes([kind]) + payload) != crc:
            raise ValueError('Invalid W&B record checksum.')
        if len(chunks) <= MAX_RECORD:
            chunks.extend(payload)
        if kind in (1, 4):
            return bytes(chunks) if len(chunks) <= MAX_RECORD else None
        first = False


class _Series:
    """Pair adjacent buckets as the stream grows, keeping the peaks in each."""

    def __init__(self):
        self.count = 0
        self.width = 2
        self.buckets = []

    def append(self, step, value, wall):
        point = (value, self.count, step, wall)
        if not self.count:
            self.first = point
        self.last = point
        if self.count % self.width:
            low, high = self.buckets[-1]
            self.buckets[-1] = min(low, point), max(high, point)
        else:
            self.buckets.append((point, point))
        self.count += 1

    def compact(self, limit):
        # Before the first merge the buckets include every point. Once
        # sampled, allow two extra slots for endpoints that aren't extrema.
        while 2 * len(self.buckets) + (2 if self.width > 2 else 0) > limit:
            pairs = []
            for i in range(0, len(self.buckets), 2):
                a, b = self.buckets[i]
                c, d = self.buckets[min(i + 1, len(self.buckets) - 1)]
                pairs.append((min(a, c), max(b, d)))
            self.buckets = pairs
            self.width *= 2

    def export(self, tag):
        # The second tuple item is the insertion index, independent of
        # training step resets. Deduplicate shared extrema and endpoints.
        points = {self.first, self.last}
        for pair in self.buckets:
            points.update(pair)
        return {'tag': tag, 'count': self.count,
                'points': [[step, value, wall] for value, _, step, wall in
                           sorted(points, key=lambda item: item[1])]}


def _edges(stream, end):
    # Check both ends of the previous extent before assuming a write was
    # append-only. Rotation and truncation also invalidate the cursor.
    stream.seek(0)
    head = stream.read(min(1024, end))
    stream.seek(max(0, end - 1024))
    return head, stream.read(min(1024, end))


class _Reader:
    def __init__(self):
        self.lock = Lock()
        self.previous = None

    def _add(self, tag, step, value, wall):
        if tag not in self.series:
            if not valid_tag(tag):
                self.warnings.add('Skipped invalid or long metric names.')
                return
            if len(self.series) >= MAX_TAGS:
                self.warnings.add(f'Showing the first {MAX_TAGS} metrics.')
                return
            self.series[tag] = _Series()
            self.limit = min(MAX_POINTS, POINT_BUDGET // len(self.series))
            for series in self.series.values():
                series.compact(self.limit)
        series = self.series[tag]
        series.append(step, value, wall if _finite(wall) else None)
        series.compact(self.limit)

    def _json_row(self, stream, end):
        data = stream.readline(min(MAX_RECORD + 1, end - stream.tell()))
        if not data:
            raise EOFError  # The writer truncated the file since fstat.
        if len(data) > MAX_RECORD:
            raise ValueError('W&B history line exceeds 8 MiB.')
        if not data.strip():
            return None
        try:
            row = json.loads(data)
        except ValueError:
            if not data.endswith(b'\n'):
                raise EOFError from None
            raise ValueError('Invalid W&B history JSON.') from None
        if not isinstance(row, dict):
            raise ValueError('Expected a W&B history object.')
        # Accept a valid final object without a newline, then revalidate
        # the line boundary if the file grows.
        self.unterminated = not data.endswith(b'\n')
        return row

    def _scan(self, stream, end, kind):
        stream.seek(self.offset)
        if self.offset == 0 and kind == 'wandb' and end:
            header = _exact(stream, 7)
            if header[:6] != b':W&B\xe1\xbe' or header[6] > 1:
                raise ValueError('Invalid or unsupported W&B log header.')
            self.offset = stream.tell()
        while stream.tell() < end:
            if kind == 'jsonl':
                row = self._json_row(stream, end)
            else:
                row = None
                if kind == 'tensorboard':
                    data = _event_record(stream, end)
                else:
                    data = _wandb_record(stream, end)
                if data is None:
                    self.warnings.add('Skipped records larger than 8 MiB.')
                elif kind == 'tensorboard':
                    for point in _tensorboard(data):
                        self._add(*point)
                else:
                    row = _wandb_history(data)
            if row is not None:
                step = row.get('_step', self.rows)
                if _finite(step):
                    for tag, value in _scalars(row):
                        self._add(tag, step, value, row.get('_timestamp'))
                self.rows += 1
            self.offset = stream.tell()

    def _can_resume(self, stream, info):
        prev = self.previous
        if not prev or not os.path.samestat(prev, info):
            return False
        appended = info.st_size > prev.st_size and not self.unterminated
        unchanged = (info.st_size == prev.st_size and info.st_mtime_ns == prev.st_mtime_ns
                     and info.st_ctime_ns == prev.st_ctime_ns)
        return (appended or unchanged) and _edges(stream, prev.st_size) == self.edges

    def read(self, stream, kind):
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Metrics require a regular file.')
        if info.st_size > MAX_FILE:
            raise ValueError('Training logs are limited to 256 MiB.')
        if not self._can_resume(stream, info):
            self.offset = self.rows = 0
            self.series = {}
            self.warnings = set()
            self.unterminated = False

        self.previous = None  # Invalidate on a malformed record or failed read.
        pending = False
        try:
            self._scan(stream, info.st_size, kind)
        except EOFError:
            pending = True
        except (AttributeError, TypeError, OverflowError, RecursionError, struct.error,
                UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError('Invalid training log record.') from exc
        self.edges = _edges(stream, info.st_size)
        self.previous = info
        warnings = sorted(self.warnings)
        if pending:
            warnings.append('Waiting for the last record to finish.')
        result = {'series': [s.export(tag) for tag, s in self.series.items()]}
        if any(len(s['points']) < s['count'] for s in result['series']):
            warnings.append('Sampled long series, retaining peaks and endpoints.')
        if warnings:
            result['warning'] = ' '.join(warnings)
        return result


@lru_cache(maxsize=4)
def _reader(path, kind):
    return _Reader()


def read_metrics(path: Path, kind: str) -> dict:
    """Return bounded scalar series in log order, or raise ValueError/OSError."""
    if kind not in ('tensorboard', 'wandb'):
        raise ValueError('Unsupported training log type.')
    if kind == 'wandb' and path.suffix.lower() == '.jsonl':
        kind = 'jsonl'
    reader = _reader(path.absolute(), kind)
    flags = os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with reader.lock, os.fdopen(os.open(path, flags), 'rb') as stream:
        return reader.read(stream, kind)
