"""Resolve workspace references independently of layout revisions and undo history."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import stat
import sys
import threading
import time
import uuid


EXCLUDED_DIRECTORIES = {".chalkboard", ".git", "__pycache__"}


def excluded_path(relative_path):
    return any(part in EXCLUDED_DIRECTORIES for part in relative_path.parts)


# A deleted inode can be reused immediately. Python exposes birth time on
# macOS. On Linux request it from libc when both libc and the volume support it.
_statx = getattr(ctypes.CDLL(None), "statx", None) if sys.platform == "linux" else None


class _Statx(ctypes.Structure):
    # Linux UAPI <linux/stat.h>, through stx_btime, with space for the full result.
    _fields_ = [("mask", ctypes.c_uint32), ("_unused", ctypes.c_byte * 28),
                ("ino", ctypes.c_uint64), ("_unused2", ctypes.c_byte * 40),
                ("seconds", ctypes.c_int64), ("nanos", ctypes.c_uint32),
                ("_rest", ctypes.c_byte * 164)]


if _statx:
    _statx.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint, ctypes.POINTER(_Statx)]


def _birth(path, status):
    if hasattr(status, "st_birthtime"):
        return getattr(status, "st_birthtime_ns", int(status.st_birthtime * 1e9))
    if _statx:
        result = _Statx()
        # AT_FDCWD, AT_SYMLINK_NOFOLLOW, STATX_INO | STATX_BTIME
        if (_statx(-100, os.fsencode(path), 0x100, 0x900, ctypes.byref(result)) == 0
                and result.mask & 0x800 and result.ino == status.st_ino):
            return result.seconds * 10**9 + result.nanos
    return None


def _trackable(path):
    relative = Path(path)
    return not relative.is_absolute() and ".." not in relative.parts and not excluded_path(relative)


def _identity(path):
    try:
        if path.resolve(strict=True) != path:
            return None
        status = path.lstat()
    except (OSError, RuntimeError, ValueError):
        return None
    folder = stat.S_ISDIR(status.st_mode)
    if not status.st_ino or not (folder or stat.S_ISREG(status.st_mode)):
        return None
    birth = _birth(path, status)
    # On volumes without creation times be conservative about inode reuse.
    stamp = birth if birth is not None else f"m{status.st_mtime_ns}"
    return f"{status.st_ino}:{status.st_dev}:{int(folder)}:{stamp}"


def _find(root, wanted):
    """One walk for all missing sources. Never traverse links or match by name."""
    inodes = {int(key.split(':', 1)[0]) for key in wanted}
    found = {}
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if entry.name in EXCLUDED_DIRECTORIES:
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        if entry.inode() not in inodes or entry.is_symlink():
                            continue
                        path = Path(entry.path)
                        key = _identity(path)
                        if key in wanted:
                            # A hard-linked file has no unique new location.
                            status = entry.stat(follow_symlinks=False)
                            if stat.S_ISREG(status.st_mode) and status.st_nlink > 1:
                                continue
                            relative = str(path.relative_to(root))
                            relative.encode("utf-8")  # Skip names SQLite cannot store.
                            found[key] = relative
                            if len(found) == len(wanted):
                                return found
                    except (OSError, UnicodeError):
                        continue
        except OSError:
            continue
    return found


class SourceTracker:
    def __init__(self, root):
        self.root = root
        self._lock = threading.Lock()
        self._misses = {}

    def setup(self, conn):
        """Add optional metadata to v2, including references only in history."""
        conn.execute("CREATE INDEX IF NOT EXISTS source_by_id ON source_ids(id)")
        conn.execute("CREATE TABLE IF NOT EXISTS source_identity (id TEXT PRIMARY KEY, identity TEXT NOT NULL)")
        conn.execute("CREATE INDEX IF NOT EXISTS by_identity ON source_identity(identity)")
        conn.execute("CREATE TABLE IF NOT EXISTS source_alias (id TEXT, path TEXT, PRIMARY KEY(id,path))")
        rows = conn.execute("SELECT id,path FROM source_ids LEFT JOIN source_identity USING(id) "
                            "WHERE identity IS NULL").fetchall()
        for source_id, path in rows:
            self.remember(conn, source_id, path)

    def remember(self, conn, source_id, path):
        if _trackable(path):
            key = _identity(self.root / path)
            if key:
                conn.execute("INSERT OR REPLACE INTO source_identity VALUES (?,?)", (source_id, key))

    def register(self, conn, path):
        row = conn.execute("SELECT id FROM source_ids WHERE path=?", (path,)).fetchone()
        if row:
            self.remember(conn, row[0], path)
            return row[0]
        # A user can add the moved file on another board before the next poll.
        if _trackable(path):
            key = _identity(self.root / path)
            rows = conn.execute("SELECT id,path FROM source_ids JOIN source_identity USING(id) "
                                "WHERE identity=?", (key,)).fetchall()
            if len(rows) == 1 and _identity(self.root / rows[0][1]) != key:
                source_id, old = rows[0]
                self._move(conn, source_id, old, path)
                return source_id
        source_id = "source_" + uuid.uuid4().hex
        conn.execute("INSERT INTO source_ids VALUES (?,?)", (path, source_id))
        self.remember(conn, source_id, path)
        return source_id

    @staticmethod
    def _move(conn, source_id, old, new):
        # A clipboard may still contain the old (id, path) pair.
        conn.execute("INSERT OR IGNORE INTO source_alias VALUES (?,?)", (source_id, old))
        conn.execute("UPDATE source_ids SET path=? WHERE id=? AND path=?", (new, source_id, old))

    def _search(self, missing):
        # Share a failed lookup across concurrent preview requests. Retry on
        # the following poll, then back off for persistently missing files.
        with self._lock:
            now = time.monotonic()
            due = {key for key in missing if self._misses.get(key, (0, 0))[0] <= now}
            if not due:
                return {}
            found = _find(self.root, due)
            for key in due:
                if found.get(key):
                    self._misses.pop(key, None)
                else:
                    delay = min(30, max(0.75, 2 * self._misses.get(key, (0, 0))[1]))
                    self._misses[key] = (time.monotonic() + delay, delay)
            return found

    @staticmethod
    def _locations(conn, ids):
        rows = {}
        ids = list(ids)
        for start in range(0, len(ids), 500):
            batch = ids[start:start + 500]
            params = ",".join("?" for _ in batch)
            for source_id, path, key in conn.execute(
                    "SELECT id,path,identity FROM source_ids LEFT JOIN source_identity USING(id) "
                    f"WHERE id IN ({params})", batch):
                rows[source_id] = (path, key)

        return rows

    def _reconcile(self, conn, rows, replaced):
        missing, changed = set(), set()
        for source_id, (path, key) in rows.items():
            if not _trackable(path):
                continue
            current = _identity(self.root / path)
            if current == key:
                if key in self._misses:
                    with self._lock:
                        self._misses.pop(key, None)
                continue
            if current:
                changed.add(source_id)
            # Check whether the original moved before accepting a replacement.
            # A known application save or an mtime-only change needs no scan.
            if key and not replaced and (not current or key.split(":")[:2] != current.split(":")[:2]):
                missing.add(key)

        found = self._search(missing) if missing else {}
        updates = changed | {sid for sid, (_, key) in rows.items() if key in found}
        if not updates:
            return

        # Scan outside the write transaction. Recheck the locations in case
        # another viewer (or an editor) changed them while we searched.
        conn.execute("BEGIN IMMEDIATE")
        latest = self._locations(conn, updates)
        for source_id, (old, key) in latest.items():
            if rows[source_id] != (old, key):
                rows[source_id] = (old, key)
                continue
            new = found.get(key)
            if (new and _identity(self.root / old) != key and _identity(self.root / new) == key
                    and not conn.execute("SELECT 1 FROM source_ids WHERE path=?", (new,)).fetchone()):
                self._move(conn, source_id, old, new)
                rows[source_id] = (new, key)
            elif source_id in changed:
                self.remember(conn, source_id, old)

    def refresh(self, conn, nodes, *, replaced=False):
        """Resolve stable IDs, including snapshots restored by undo or redo."""
        ids = {node["source"]["id"] for node in nodes if "source" in node}
        ids.update(node["csv_id"] for node in nodes if "csv_id" in node)
        if not ids:
            return
        rows = self._locations(conn, ids)
        self._reconcile(conn, rows, replaced)
        for node in nodes:
            if source := node.get("source"):
                if source["id"] in rows:
                    path = rows[source["id"]][0]
                    source.update(path=path, name=(self.root / path).name)
            elif "csv_id" in node and node["csv_id"] in rows:
                node["graph"]["file"] = rows[node["csv_id"]][0]
