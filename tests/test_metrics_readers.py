"""Read actual SDK encodings, including incomplete records during training."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from chalkboard.metrics import read_metrics


# TensorBoard 2.22 RecordWriter, Event with simple_value, float_val,
# tensor_content, int64_val, half_val, NaN, a rank-one tensor and an image.
EVENT = base64.b64decode(
    'oAAAAAAAAAAqVXIlCQAAAAAA4F5AEPf//////////wEqiQEKDQoGc2ltcGxlFQAAoL8KDQoBZkIICAEqBAAAYEAKEQoBZEIM'
    'CAIiCAAAAAAAAAHAChMKAWlCDggJUgr+//////////8BCgsKAWhCBggTagKAeAoKCgNuYW4VAADAfwoYCgZ2ZWN0b3JCDggB'
    'EgQSAggBKgQAAIBACg4KBWltYWdlIgUiAzEyM/haGCc='
)
# W&B 0.32 Record with HistoryStep and typed HistoryItems (no value_json).
HISTORY = base64.b64decode(
    'ElIKFhIFdHJhaW4SBGxvc3MxAAAAAAAA4D8KCQoFY291bnQoAwoVCgpfdGltZXN0YW1w'
    'MQAAAAAA4F5ACggKA2JhZDoBeAoICgRja3B0IAESAggJ'
)
HEADER = b':W&B\xe1\xbe\x01'


def fragment(kind, payload):
    checksum = zlib.crc32(bytes([kind]) + payload)
    return struct.pack('<IHB', checksum, len(payload), kind) + payload


def points(result):
    return {series['tag']: series['points'] for series in result['series']}


class ReaderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.event = root / 'events.out.tfevents.test'
        self.run = root / 'run-test.wandb'
        self.history = root / 'wandb-history.jsonl'

    def test_tensorboard_scalar_encodings(self):
        self.event.write_bytes(EVENT)
        result = read_metrics(self.event, 'tensorboard')
        self.assertEqual(points(result), {
            'simple': [[-9, -1.25, 123.5]], 'f': [[-9, 3.5, 123.5]],
            'd': [[-9, -2.125, 123.5]], 'i': [[-9, -2, 123.5]], 'h': [[-9, 1, 123.5]]
        })
        self.assertNotIn('warning', result)
        self.assertEqual(self.event.read_bytes(), EVENT)

    def test_wandb_typed_values_across_blocks(self):
        # A non-history record and a 3-byte padding trailer. The next record
        # spans three 32 KiB blocks with a long ignored output field.
        padding = fragment(1, b'\x22\xeb\xff\x01' + bytes(32747)) + bytes(3)
        self.assertEqual(len(HEADER + padding), 32768)
        payload = HISTORY + b'\xc2\x0c\x80\x80\x04' + bytes(65536)
        self.run.write_bytes(HEADER + padding + fragment(2, payload[:32761])
                              + fragment(3, payload[32761:65522]))
        self.assertEqual(read_metrics(self.run, 'wandb')['series'], [])
        with self.run.open('ab') as f:
            f.write(fragment(4, payload[65522:]))
        self.assertEqual(points(read_metrics(self.run, 'wandb')),
                         {'train/loss': [[9, 0.5, 123.5]], 'count': [[9, -2, 123.5]]})

    def test_partial_records_do_not_duplicate_on_append(self):
        for path, kind, header, data in [
            (self.event, 'tensorboard', b'', EVENT),
            (self.run, 'wandb', HEADER, fragment(1, HISTORY)),
            (self.history, 'wandb', b'', b'{"_step": 5, "loss": 1}\n')
        ]:
            with self.subTest(kind=path.name):
                path.write_bytes(header + data)
                first = read_metrics(path, kind)['series']
                for chunk in [data[:3], data[3:-2]]:
                    with path.open('ab') as stream:
                        stream.write(chunk)
                    result = read_metrics(path, kind)
                    self.assertIn('warning', result)
                    self.assertEqual(result['series'], first)
                with path.open('ab') as stream:
                    stream.write(data[-2:])
                with ThreadPoolExecutor(4) as pool:
                    for result in pool.map(lambda _: read_metrics(path, kind), range(8)):
                        self.assertNotIn('warning', result)
                        self.assertEqual(result['series'][0]['points'], first[0]['points'] * 2)

    def test_json_filters_and_replacement(self):
        self.history.write_text('{"_timestamp":1,"_runtime":0,"train":{"x":2,"y":3},'
                                '"s":"4","b":true,"m":{"_type":"image","width":42},'
                                '"bad":NaN,"inf":1e999,"\\ud800":1," ":1,"\\u0000":1}\n')
        self.assertEqual(points(read_metrics(self.history, 'wandb')),
                         {'train/x': [[0, 2, 1]], 'train/y': [[0, 3, 1]]})
        self.history.write_text('{"z":1}')
        self.assertEqual(points(read_metrics(self.history, 'wandb')), {'z': [[0, 1, None]]})
        self.history.write_text('{"z":2}\n{"z":3}\n')
        self.assertEqual(points(read_metrics(self.history, 'wandb')),
                         {'z': [[0, 2, None], [1, 3, None]]})
        self.history.write_text('{"z":4}\n{"z":5}\n{"z":6}\n')
        self.assertEqual(points(read_metrics(self.history, 'wandb'))['z'][0], [0, 4, None])
        self.run.write_text('{"z":0}\n' * 10)
        os.replace(self.run, self.history)
        self.assertEqual(len(points(read_metrics(self.history, 'wandb'))['z']), 10)

    def test_sampling_preserves_extrema_endpoints_and_count(self):
        self.history.write_text(''.join(json.dumps({'x': {514: 40000, 515: -1}.get(i, i)}) + '\n'
                                        for i in range(12000)))
        result = read_metrics(self.history, 'wandb')
        series = result['series'][0]
        self.assertEqual(series['count'], 12000)
        self.assertLessEqual(len(series['points']), 4096)
        self.assertEqual(series['points'][0], [0, 0, None])
        self.assertEqual(series['points'][-1], [11999, 11999, None])
        self.assertIn([514, 40000, None], series['points'])
        self.assertIn([515, -1, None], series['points'])
        self.assertIn('warning', result)
        self.history.write_text(json.dumps({str(i): i for i in range(150)}) + '\n')
        result = read_metrics(self.history, 'wandb')
        self.assertEqual(len(result['series']), 128)
        self.assertIn('warning', result)

    def test_malformed_and_oversized_logs(self):
        for path, kind, data in [
            (self.event, 'tensorboard', EVENT[:-1] + b'X'),
            (self.event, 'tensorboard', b'-' * 20),
            (self.run, 'wandb', HEADER + fragment(1, b'\x12\x05?')),
            (self.run, 'wandb', HEADER + fragment(1, HISTORY)[:-1] + b'!'),
            (self.run, 'wandb', HEADER[:-1] + b'\x02'),
            (self.history, 'wandb', b'not JSON\n'),
            (self.history, 'wandb', b'[]\n')
        ]:
            with self.subTest(kind=kind, data=data):
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    read_metrics(path, kind)
        self.event.write_bytes(EVENT)
        with patch('chalkboard.metrics.MAX_RECORD', 32):
            result = read_metrics(self.event, 'tensorboard')
            self.assertEqual(result['series'], [])
            self.assertIn('warning', result)
        with patch('chalkboard.metrics.MAX_FILE', 32), self.assertRaises(ValueError):
            read_metrics(self.event, 'tensorboard')

    @unittest.skipUnless(hasattr(os, 'mkfifo') and hasattr(os, 'O_NOFOLLOW'), 'POSIX only')
    def test_reject_special_file_and_replacement_symlink(self):
        os.mkfifo(self.history)
        with self.assertRaises(ValueError):
            read_metrics(self.history, 'wandb')
        self.event.write_bytes(EVENT)
        self.run.symlink_to(self.event)
        with self.assertRaises(OSError):
            read_metrics(self.run, 'wandb')
