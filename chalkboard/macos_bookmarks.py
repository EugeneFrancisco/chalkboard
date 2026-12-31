"""Ordinary file bookmarks via macOS Core Foundation, with no PyObjC dependency."""
from __future__ import annotations

import ctypes as ct
import os
from pathlib import Path
import sys


def _load():
    if sys.platform != "darwin":
        return None
    try:
        cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        ref, index, flags, boolean = ct.c_void_p, ct.c_long, ct.c_ulong, ct.c_ubyte

        def bind(name, result, *args):
            function = getattr(cf, name)
            function.restype = result
            function.argtypes = args

        bind("CFURLCreateFromFileSystemRepresentation", ref, ref, ct.c_char_p, index, boolean)
        bind("CFURLCreateBookmarkData", ref, ref, ref, flags, ref, ref, ref)
        bind("CFDataGetLength", index, ref)
        bind("CFDataGetBytePtr", ref, ref)
        bind("CFDataCreate", ref, ref, ct.c_char_p, index)
        bind("CFURLCreateByResolvingBookmarkData", ref, ref, ref, flags, ref, ref, ct.POINTER(boolean), ref)
        bind("CFURLGetFileSystemRepresentation", boolean, ref, boolean, ct.POINTER(ct.c_char), index)
        bind("CFRelease", None, ref)
        return cf
    except (OSError, AttributeError):
        return None


_cf = _load()
available = _cf is not None


def create(path: Path, *, folder: bool) -> bytes | None:
    raw = os.fsencode(path)
    url = _cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), folder)
    if not url:
        return None
    try:
        data = _cf.CFURLCreateBookmarkData(None, url, 0, None, None, None)
        if not data:
            return None
        try:
            return ct.string_at(_cf.CFDataGetBytePtr(data), _cf.CFDataGetLength(data))
        finally:
            _cf.CFRelease(data)
    finally:
        _cf.CFRelease(url)


def resolve(bookmark: bytes) -> Path | None:
    data = _cf.CFDataCreate(None, bookmark, len(bookmark))
    if not data:
        return None
    try:
        # kCFURLBookmarkResolutionWithoutUIMask | WithoutMountingMask
        options = (1 << 8) | (1 << 9)
        stale = ct.c_ubyte()
        url = _cf.CFURLCreateByResolvingBookmarkData(
            None, data, options, None, None, ct.byref(stale), None)
        if not url:
            return None
        try:
            # A stale bookmark may still resolve. The tracker validates the
            # location and creates a fresh bookmark when it accepts a move.
            path = ct.create_string_buffer(4096)
            if _cf.CFURLGetFileSystemRepresentation(url, True, path, len(path)):
                return Path(os.fsdecode(path.value))
        finally:
            _cf.CFRelease(url)
    finally:
        _cf.CFRelease(data)
    return None
