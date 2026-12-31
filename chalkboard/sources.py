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

from . import macos_bookmarks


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


def _candidate(root, path, *, folder):
    """Validate both a native bookmark result and a directory scan hit."""
    try:
        relative = path.relative_to(root)
        if not _trackable(relative):
            return None
        key = _identity(path)  # Reject symlinks, including parent components.
        if not key:
            return None
        status = path.lstat()
        if stat.S_ISDIR(status.st_mode) != folder or (not folder and status.st_nlink > 1):
            return None
        str(relative).encode("utf-8")  # Skip names SQLite cannot store.
        return str(relative), key
    except (OSError, ValueError):
        return None


def _matches(saved, current):
    if saved == current:
        return True
    if sys.platform != "darwin":
        return False
    # Pre-3.12 Python saved st_birthtime via a float. Allow for its rounding
    # when recovering an already moved file after switching Python versions.
    prefix, stamp = saved.rsplit(":", 1)
    other, now = current.rsplit(":", 1)
    return (prefix == other and stamp.isdecimal() and now.isdecimal()
            and abs(int(stamp) - int(now)) < 1000)


def _find(root, wanted):
    """One walk for all missing sources. Never traverse links or match by name."""
    inodes = {}
    for key in wanted:
        inodes.setdefault(int(key.split(":", 1)[0]), []).append(key)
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
                        if entry.is_symlink():
                            continue
                        # On macOS compare stat IDs throughout, even for a
                        # filesystem whose directory records give different IDs.
                        inode = (entry.stat(follow_symlinks=False).st_ino
                                 if sys.platform == "darwin" else entry.inode())
                        for key in inodes.get(inode, ()):
                            hit = _candidate(root, Path(entry.path), folder=key.split(":")[2] == "1")
                            if hit and _matches(key, hit[1]):
                                found[key] = hit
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

    @staticmethod
    def needs_setup(conn):
        table = "source_bookmarks" if macos_bookmarks.available else "source_identity"
        return conn.execute("SELECT count(*) FROM sqlite_master WHERE name IN (?, 'source_locations')",
                            (table,)).fetchone()[0] != 2

    def setup(self, conn):
        """Add optional metadata to v2, including references only in history."""
        conn.execute("CREATE INDEX IF NOT EXISTS source_by_id ON source_ids(id)")
        # source_ids maps a path to the preferred ID for new nodes. A move
        # can land on a path still referenced by another board or its history.
        # Keep those other IDs resolvable without changing the v2 path index.
        conn.execute("CREATE TABLE IF NOT EXISTS source_displaced (id TEXT PRIMARY KEY, path TEXT NOT NULL)")
        conn.execute("CREATE VIEW IF NOT EXISTS source_locations AS "
                     "SELECT id,path,1 AS preferred FROM source_ids UNION ALL "
                     "SELECT id,path,0 FROM source_displaced")
        conn.execute("CREATE TABLE IF NOT EXISTS source_identity (id TEXT PRIMARY KEY, identity TEXT NOT NULL)")
        conn.execute("CREATE INDEX IF NOT EXISTS by_identity ON source_identity(identity)")
        conn.execute("CREATE TABLE IF NOT EXISTS source_alias (id TEXT, path TEXT, PRIMARY KEY(id,path))")
        if macos_bookmarks.available:
            conn.execute("CREATE TABLE IF NOT EXISTS source_bookmarks (id TEXT PRIMARY KEY, data BLOB NOT NULL)")
        rows = conn.execute("SELECT id,path FROM source_locations LEFT JOIN source_identity USING(id) "
                            "WHERE identity IS NULL").fetchall()
        for source_id, path in rows:
            self.remember(conn, source_id, path)

        if macos_bookmarks.available:
            # Seed existing references only while the original is still there.
            # Never attach a new occupant of the old path before reconciliation.
            rows = conn.execute("SELECT id,path,identity FROM source_locations JOIN source_identity USING(id) "
                                "LEFT JOIN source_bookmarks USING(id) WHERE data IS NULL").fetchall()
            for source_id, path, key in rows:
                if _trackable(path) and _identity(self.root / path) == key:
                    self._bookmark(conn, source_id, path, key)

    def _bookmark(self, conn, source_id, path, key):
        data = macos_bookmarks.create(self.root / path, folder=key.split(":")[2] == "1")
        if data:
            conn.execute("INSERT OR REPLACE INTO source_bookmarks VALUES (?,?)", (source_id, data))
        else:
            conn.execute("DELETE FROM source_bookmarks WHERE id=?", (source_id,))

    def remember(self, conn, source_id, path):
        if _trackable(path):
            key = _identity(self.root / path)
            if key:
                conn.execute("INSERT OR REPLACE INTO source_identity VALUES (?,?)", (source_id, key))
                if macos_bookmarks.available:
                    self._bookmark(conn, source_id, path, key)

    def register(self, conn, path):
        preferred = conn.execute("SELECT id,identity FROM source_ids LEFT JOIN source_identity USING(id) "
                                 "WHERE path=?", (path,)).fetchone()
        # Someone may add the file between a move and the next poll. Check
        # the actual file before treating a reused path as an atomic rewrite.
        key = _identity(self.root / path) if _trackable(path) else None
        if key and (not preferred or preferred["identity"] != key):
            rows = conn.execute("SELECT DISTINCT path FROM source_locations JOIN source_identity USING(id) "
                                "WHERE identity=?", (key,)).fetchall()
            if len(rows) == 1 and _identity(self.root / rows[0]["path"]) != key:
                return self._move(conn, key, rows[0]["path"], path)[0]
        if preferred:
            source_id = preferred["id"]
        else:
            source_id = "source_" + uuid.uuid4().hex
            conn.execute("INSERT INTO source_ids VALUES (?,?)", (path, source_id))
        self.remember(conn, source_id, path)
        return source_id

    def _move(self, conn, key, old, new):
        # IDs that already share this exact file travel together. Preserve
        # their preference order regardless of which board noticed the move.
        ids = [row[0] for row in conn.execute(
            "SELECT id FROM source_locations JOIN source_identity USING(id) "
            "WHERE identity=? AND path=? ORDER BY preferred DESC,id", (key, old))]
        preferred = ids[0]
        # A previous occupant may itself have moved. Retain its identity and
        # last path for independent recovery, including during a path swap.
        conn.execute("DELETE FROM source_ids WHERE id=?", (preferred,))
        conn.execute("DELETE FROM source_displaced WHERE id=?", (preferred,))
        conn.execute("INSERT INTO source_displaced SELECT id,path FROM source_ids WHERE path=?", (new,))
        conn.execute("INSERT OR REPLACE INTO source_ids(path,id) VALUES (?,?)", (new, preferred))
        conn.executemany("UPDATE source_displaced SET path=? WHERE id=?", ((new, sid) for sid in ids[1:]))
        for source_id in ids:
            # A clipboard may still contain the old (id, path) pair.
            conn.execute("INSERT OR IGNORE INTO source_alias VALUES (?,?)", (source_id, old))
            self.remember(conn, source_id, new)
        return ids

    def _search(self, conn, missing):
        # Share a failed lookup across concurrent preview requests. Retry on
        # the following poll, then back off for persistently missing files.
        with self._lock:
            now = time.monotonic()
            due = {key for key in missing if self._misses.get(key, (0, 0))[0] <= now}
            if not due:
                return {}
            found = {}
            if macos_bookmarks.available:
                for key in due:
                    source_id, old = missing[key]
                    row = conn.execute("SELECT data FROM source_bookmarks WHERE id=?", (source_id,)).fetchone()
                    if not row:
                        continue
                    path = macos_bookmarks.resolve(row[0])
                    if path and path != self.root / old:
                        hit = _candidate(self.root, path, folder=key.split(":")[2] == "1")
                        if hit:
                            found[key] = hit
            if unresolved := due - found.keys():
                found.update(_find(self.root, unresolved))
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
                    "SELECT id,path,identity FROM source_locations LEFT JOIN source_identity USING(id) "
                    f"WHERE id IN ({params})", batch):
                rows[source_id] = (path, key)

        return rows

    def _reconcile(self, conn, rows, replaced):
        missing, changed = {}, set()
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
                missing[key] = (source_id, path)

        found = self._search(conn, missing) if missing else {}
        updates = changed | {sid for sid, (_, key) in rows.items() if key in found}
        if not updates:
            return

        # Scan outside the write transaction. Recheck the locations in case
        # another viewer (or an editor) changed them while we searched.
        conn.execute("BEGIN IMMEDIATE")
        latest = self._locations(conn, updates)
        moved = set()
        for source_id, (old, key) in latest.items():
            if source_id in moved:
                continue
            if rows[source_id] != (old, key):
                rows[source_id] = (old, key)
                continue
            new, observed = found.get(key, (None, None))
            if new and _identity(self.root / old) != key and _identity(self.root / new) == observed:
                for moved_id in self._move(conn, key, old, new):
                    rows[moved_id] = (new, observed)
                    moved.add(moved_id)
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
