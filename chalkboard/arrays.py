"""Read-only, bounded slices for NumPy file nodes and linked plots."""
from __future__ import annotations

import math
import os
from pathlib import Path
from tokenize import TokenError
from zipfile import BadZipFile, ZipFile, ZIP_STORED, ZIP_DEFLATED
import zlib

SUFFIXES = {".npy", ".npz"}
MAX_BYTES = 64 * 1024 * 1024
PAGE_ROWS, PAGE_COLUMNS = 128, 32


class InvalidSlice(ValueError):
    pass


def validate(settings):
    if not isinstance(settings, dict) or settings.keys() - {"key", "axes", "indices"}:
        raise InvalidSlice("NumPy settings accept key, axes and indices.")
    if "key" in settings:
        key = settings["key"]
        if not isinstance(key, str) or len(key) > 256 or not key.isprintable():
            raise InvalidSlice("Choose an array name from the NPZ file.")
    axes = settings.get("axes", [])
    if (not isinstance(axes, list) or len(axes) > 2 or
            any(type(axis) is not int or not 0 <= axis < 64 for axis in axes) or
            len(axes) != len(set(axes))):
        raise InvalidSlice("Choose distinct, zero-based NumPy axes.")
    fixed = settings.get("indices", {})
    if (not isinstance(fixed, dict) or any(
            not isinstance(k, str) or len(k) > 2 or not k.isdecimal() or str(int(k)) != k or
            int(k) in axes or int(k) >= 64 or type(v) is not int or not 0 <= v < MAX_BYTES
            for k, v in fixed.items())):
        raise InvalidSlice("Supply nonnegative integer indices for fixed dimensions only.")


def _header(stream):
    # Avoid constructing an array from a malicious declared shape or dtype.
    # Only the raw fixed-size data buffer is ever decoded, never a pickle.
    from numpy.lib import format

    version = format.read_magic(stream)
    if version not in ((1, 0), (2, 0), (3, 0)):
        raise ValueError("Unsupported NumPy file version.")
    # Check the declared size before NumPy reads the header into memory.
    # Formats 2 and 3 use the same length prefix and, for the scalar dtypes
    # supported here, have identical ASCII headers.
    start = stream.tell()
    length = int.from_bytes(stream.read(2 if version == (1, 0) else 4), "little")
    if length > 10000:
        raise ValueError("NumPy header exceeds 10,000 bytes.")
    stream.seek(start)
    read = format.read_array_header_1_0 if version == (1, 0) else format.read_array_header_2_0
    shape, order, dtype = read(stream)
    if dtype.kind not in "biufcSU" or dtype.hasobject or not 0 < dtype.itemsize <= 1024:
        raise ValueError("Choose a numeric, boolean or short string array without objects or records.")
    if len(shape) > 64 or any(type(n) is not int or not 0 <= n <= MAX_BYTES for n in shape):
        raise ValueError("Invalid NumPy shape.")
    size = math.prod(shape) * dtype.itemsize
    if size > MAX_BYTES:
        raise ValueError("NumPy arrays are limited to 64 MiB.")
    return shape, order, dtype, size


def _slice(stream, length, keys, settings, metadata_only):
    import numpy as np

    shape, order, dtype, size = _header(stream)
    if stream.tell() + size != length:
        raise ValueError("Array size does not match its NumPy header.")
    axes = settings.get("axes", list(range(min(2, len(shape)))))
    if len(axes) != min(2, len(shape)) or any(i >= len(shape) for i in axes):
        raise InvalidSlice("Choose two axes within this array's dimensions.")
    fixed = {str(i): 0 for i in range(len(shape)) if i not in axes}
    for key, value in settings.get("indices", {}).items():
        if key not in fixed or value >= max(1, shape[int(key)]):
            raise InvalidSlice("Index outside this slice's fixed dimensions.")
        fixed[key] = value
    view = {"axes": axes, "indices": fixed}
    if keys:
        view["key"] = settings.get("key", keys[0])
    rows = shape[axes[0]] if axes else 1
    columns = shape[axes[1]] if len(axes) == 2 else 1
    if 0 in shape:
        rows = columns = 0
    info = dict(shape=list(shape), dtype=str(dtype), keys=keys, numpy=view,
                total_rows=rows, total_columns=columns)
    if metadata_only:
        return info, None
    raw = stream.read(size + 1)
    if len(raw) != size:
        raise ValueError("Array size does not match its NumPy header.")
    array = np.frombuffer(raw, dtype=dtype).reshape(shape, order="F" if order else "C")
    if not array.size or array.ndim <= 1:
        return info, array.reshape(rows, columns)
    plane = array[tuple(fixed.get(str(i), slice(None)) for i in range(array.ndim))]
    return info, plane if axes[0] < axes[1] else plane.T


def _read(stream, archive, settings, metadata_only):
    length = os.fstat(stream.fileno()).st_size
    if length > MAX_BYTES:
        raise ValueError("NumPy files are limited to 64 MiB.")
    if not archive:
        if "key" in settings:
            raise InvalidSlice("Only NPZ archives have named arrays.")
        return _slice(stream, length, [], settings, metadata_only)
    with ZipFile(stream) as bundle:
        entries = [e for e in bundle.infolist() if e.filename.endswith(".npy")]
        keys = [e.filename[:-4] for e in entries]
        if (not 1 <= len(keys) <= 512 or len(set(keys)) != len(keys) or
                any(len(k) > 256 or not k.isprintable() for k in keys)):
            raise ValueError("Choose an NPZ with 1–512 uniquely named arrays.")
        key = settings.get("key", keys[0])
        if key not in keys:
            raise InvalidSlice("Unknown NPZ array name.")
        entry = entries[keys.index(key)]
        if entry.file_size > MAX_BYTES or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
            raise ValueError("Choose a stored or deflated array up to 64 MiB.")
        with bundle.open(entry) as member:
            return _slice(member, entry.file_size, keys, settings, metadata_only)


def _display(value):
    kind = value.dtype.kind
    if kind == "S":
        return bytes(value).decode("utf-8", "replace")
    if kind == "U":
        return str(value).encode("utf-8", "replace").decode()
    if kind in "fc" or (kind in "iu" and abs(int(value)) >= 100000):
        return format(value, ".5g")
    return str(value)


def plot_error(info):
    import numpy as np
    if np.dtype(info["dtype"]).kind not in "biuf":
        return "Plot a real numeric or boolean array."
    if not info["total_rows"]:
        return "This array is empty."
    if info["total_rows"] > 10000 or info["total_columns"] > 64:
        return "Choose a slice of up to 10,000 rows and 64 columns."
    return None


def preview(path: Path, stream, settings, *, row=0, column=0, plot=False, metadata_only=False):
    validate(settings)
    if any(type(i) is not int or not 0 <= i < MAX_BYTES for i in (row, column)):
        raise InvalidSlice("Choose nonnegative row and column offsets.")
    try:
        info, plane = _read(stream, path.suffix.lower() == ".npz", settings, metadata_only)
        if metadata_only:
            return info
        if plot:
            error = plot_error(info)
            if error:
                return dict(info, rows=[], plot_error=error)
            # Graphs consume the original values, never the rounded display labels.
            names = [f"c{i}" for i in range(plane.shape[1])]
            rows = [dict(index=i, **dict(zip(names, values))) for i, values in enumerate(
                plane.astype(float, copy=False).tolist())]
            for record in rows:
                for key, value in record.items():
                    if not math.isfinite(value):
                        record[key] = None
            return dict(info, rows=rows)
        page = plane[row:row+PAGE_ROWS, column:column+PAGE_COLUMNS]
        return dict(info, row=row, column=column, rows=[[_display(v) for v in values] for values in page])
    except (BadZipFile, EOFError, RuntimeError, TypeError, OverflowError, SyntaxError, TokenError,
            IndexError, KeyError, UnicodeError, zlib.error) as exc:
        raise ValueError("Cannot read this NumPy file.") from exc
