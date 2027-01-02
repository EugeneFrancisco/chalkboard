"""Transactional board state, shared by the CLI and localhost service.

The SQLite database is authoritative. Per-board metadata.json files are derived
projections: they can be recreated by reading a board, and are never read back
as input. This lets board state/history commit atomically without pretending
that SQLite and filesystem writes constitute one transaction. Source file
contents are never stored here and no operation writes to a referenced source.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import tempfile
import uuid

from . import arrays, arrows
from .images import IMAGE_LIMIT, IMAGE_TYPES, display_size
from .metrics import MAX_TAG_LENGTH, MAX_TAGS, valid_tag
from .office import OFFICE_SUFFIXES
from .sources import EXCLUDED_DIRECTORIES, SourceTracker, excluded_path


class ChalkboardError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
TEXT_SUFFIXES = {".txt", ".md", ".rst", ".csv", ".tsv", ".json", ".jsonl",
                 ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".py",
                 ".js", ".ts", ".jsx", ".tsx", ".css", ".html", ".xml",
                 ".sh", ".c", ".h", ".cpp", ".rs", ".go", ".sql"}
TEXT_NAMES = {"Dockerfile", "Makefile", "LICENSE", ".gitignore", ".env.example"}
METRIC_TYPES = ("tensorboard", "wandb")
METRIC_SIZE = {"width": 22, "height": 14}
NUMPY_SIZE = {"width": 18, "height": 12}
SCHEMA_VERSION = 2
HISTORY_LIMIT = 100
MAX_NODES = 10000
MAX_TEXT = 100000
MAX_COORD = 1000000
MIN_DIMENSION = 0.01
MAX_DIMENSION = 100000
COLLAPSED_WIDTH = 10
COLLAPSED_HEIGHT = 2
POWERPOINT_SIZE = {"width": 24, "height": 20}
TEXT_FLAGS = {"bold", "italic", "underline", "strikethrough"}
ARROW_STYLE = {"head", "heads", "double_headed", "snake"}
ARROW_FIELDS = ARROW_STYLE | {"start", "end", "bends"}
NODE_CHANGES = TEXT_FLAGS | ARROW_FIELDS | {
    "pdf_view", "page", "powerpoint_view", "slide", "graph", "metrics", "numpy", "x", "y", "width", "height", "text", "shape",
    "font_size", "font_family", "color", "fill", "fill_style", "stroke_width", "crop", "font_color",
    "border_color", "border_style", "rounded", "horizontal_align", "vertical_align", "auto_size",
}


def open_preview(path):
    # O_NONBLOCK closes the stat/open FIFO race on platforms with special files.
    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))
    stream = os.fdopen(descriptor, 'rb')
    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
        stream.close()
        raise ChalkboardError('UNSUPPORTED_PREVIEW', 'Only regular files can be previewed.', 415)
    return stream


def preview_kind(path):
    """Classify a regular file for both new nodes and previously saved cards."""
    name = path.name.lower()
    if name.startswith("events.out.tfevents.") and not name.endswith(".profile-empty"):
        return "tensorboard"
    if name == "wandb-history.jsonl" or (name.startswith("run-") and name.endswith(".wandb")):
        return "wandb"
    suffix = path.suffix.lower()
    if suffix in arrays.SUFFIXES:
        return "numpy"
    if suffix == ".pdf":
        return "pdf"
    if suffix in VIDEO_TYPES:
        return "video"
    if suffix in IMAGE_TYPES:
        return "image"
    if suffix in TEXT_SUFFIXES or path.name in TEXT_NAMES:
        return "text"
    return OFFICE_SUFFIXES.get(suffix, "file")


def _source_type(path, folder):
    preview = "folder" if folder else preview_kind(path)
    node_type = preview if preview in ("folder", "image", "video", "pdf", "powerpoint", "numpy", *METRIC_TYPES) else "file"
    return node_type, preview not in ("file", "folder")


def _refresh_source_type(node):
    """Upgrade generic cards in place, leaving geometry and collapse state alone."""
    kind, expandable = _source_type(Path(node["source"]["path"]), node["type"] == "folder")
    if node["type"] == "file" and kind != "file":
        node["type"] = kind
        if kind == "pdf":
            node.setdefault("page", 1)
            node.setdefault("pdf_view", "page")
    if node["type"] == "powerpoint":
        node.setdefault("slide", 1)
        node.setdefault("powerpoint_view", "slide")
    if kind == "numpy":
        node.setdefault("numpy", {})
    if kind in METRIC_TYPES:
        node.setdefault("metrics", {})
    return expandable


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def parse_command_json(value):
    """Reject the nonstandard NaN and Infinity literals accepted by json.loads."""
    def reject_constant(token):
        raise ValueError(token)

    return json.loads(value, parse_constant=reject_constant)


def _error(code, message, status=400):
    raise ChalkboardError(code, message, status)


def _number(value, label, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _error("INVALID_GEOMETRY", f"{label} must be a finite number.")
    if not low <= value <= high or not math.isfinite(value):
        _error("INVALID_GEOMETRY", f"{label} must be between {low} and {high}.")
    return value


def _string(value, label, limit=MAX_TEXT):
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        _error("INVALID_NODE", f"{label} must be text of at most {limit} characters.")
    return value


def _name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}", name):
        _error("INVALID_NAME", "Use a board name of 1–80 letters, digits, spaces, dots, underscores, or hyphens, starting with a letter or digit.")
    return name


def _fields(value, allowed, label):
    if not isinstance(value, dict):
        _error("INVALID_COMMAND", f"{label} must be an object.")
    unknown = value.keys() - allowed
    if unknown:
        _error("INVALID_COMMAND", f"Unknown {label} fields: {', '.join(sorted(unknown))}.")


def _endpoint(value):
    _fields(value, {"x", "y", "lock"}, "endpoint")
    if "lock" in value:
        lock = value["lock"]
        _fields(lock, {"id", "side", "offset"}, "lock")
        if not isinstance(lock.get("id"), str) or lock.get("side") not in tuple(arrows.SIDES):
            _error("INVALID_NODE", "A lock needs a target id and a left, right, top or bottom side.")
        _number(lock.setdefault("offset", .5), "offset", 0, 1)
    for axis in ("x", "y"):
        if axis in value or "lock" not in value:
            _number(value.get(axis), axis, -MAX_COORD, MAX_COORD)


def _layout_arrows(nodes, *, removed=(), changed=None):
    index = {n["id"]: n for n in nodes}
    for node in nodes:
        if node["type"] != "arrow":
            continue
        if changed is not None and node["id"] not in changed and not any(
                node[key].get("lock", {}).get("id") in changed for key in arrows.ENDS):
            continue
        for key in arrows.ENDS:
            if lock := node[key].get("lock"):
                if lock["id"] in removed:
                    del node[key]["lock"]
                elif lock["id"] not in index or index[lock["id"]]["type"] == "arrow":
                    _error("INVALID_NODE", "Lock to an existing non-arrow node on this board.")
        arrows.layout(node, index)


def _update_arrow(node, changes, creating):
    _fields(changes, ARROW_FIELDS | {"x", "y", "width", "height", "color", "stroke_width"}, "arrow")
    if creating and not all(key in changes for key in arrows.ENDS):
        _error("INVALID_NODE", "An arrow needs start and end points.")
    if "head" in changes and changes["head"] not in ("solid", "open"):
        _error("INVALID_NODE", "Arrow head must be solid or open.")
    for key in ("snake", "double_headed"):
        if key in changes and type(changes[key]) is not bool:
            _error("INVALID_NODE", f"{key} must be a boolean.")
    if "heads" in changes:
        if changes["heads"] not in ("start", "end", "both"):
            _error("INVALID_NODE", "heads must be start, end, or both.")
        both = changes["heads"] == "both"
        if "double_headed" in changes and changes["double_headed"] != both:
            _error("INVALID_NODE", "heads and double_headed disagree.")
        changes["double_headed"] = both
    elif "double_headed" in changes:
        changes["heads"] = "both" if changes["double_headed"] else "end"
    if "bends" in changes:
        bends = changes["bends"]
        if not isinstance(bends, list) or len(bends) > 31:
            _error("INVALID_NODE", "Supply at most 31 interior segment offsets.")
        for bend in bends:
            _number(bend, "bend", -2*MAX_COORD, 2*MAX_COORD)
    elif "start" in changes or "end" in changes or "snake" in changes:
        node["bends"] = []
    for key in arrows.ENDS:
        if key in changes:
            _endpoint(changes[key])
    if changes.keys() & {"x", "y", "width", "height"}:
        if creating or changes.keys() & {"start", "end", "bends"}:
            _error("INVALID_NODE", "Supply arrow endpoints separately from bounds transforms.")
        axis = arrows.directions(node)[0][0]
        for i, (coord, size) in enumerate((("x", "width"), ("y", "height"))):
            origin = _number(changes.get(coord, node[coord]), coord, -MAX_COORD, MAX_COORD)
            scale = _number(changes.get(size, node[size]), size, .01, 2*MAX_COORD) / node[size]
            for key in arrows.ENDS:
                point = node[key]
                if "lock" not in point:
                    value = origin + (point[coord]-node[coord])*scale
                    point[coord] = _number(value, coord, -MAX_COORD, MAX_COORD)
            for j in range(int(i != axis), len(node["bends"]), 2):
                node["bends"][j] *= scale


def _validate_metrics(settings):
    # Tags may appear later as the run progresses. Validate presentation
    # independently of the current contents and availability of the log.
    _fields(settings, {"tags", "colors", "smoothing", "x_axis", "x_range", "log_y"}, "metrics")

    tags = settings.get("tags", [])
    if (not isinstance(tags, list) or len(tags) > 8 or not all(map(valid_tag, tags))
            or len(set(tags)) != len(tags)):
        _error("INVALID_METRICS", f"Choose up to eight different nonblank metric tags of at most {MAX_TAG_LENGTH} printable characters.")
    colors = settings.get("colors", {})
    if (not isinstance(colors, dict) or len(colors) > MAX_TAGS or not all(map(valid_tag, colors))
            or any(not isinstance(c, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colors.values())):
        _error("INVALID_METRICS", f"Map up to {MAX_TAGS} metric tags to #rrggbb colors.")
    smoothing = settings.get("smoothing", 0)
    if type(smoothing) not in (int, float) or not 0 <= smoothing <= .99:
        _error("INVALID_METRICS", "Smoothing must be between 0 and 0.99.")
    if settings.get("x_axis", "step") not in ("step", "elapsed"):
        _error("INVALID_METRICS", "Choose step or elapsed for the X axis.")
    if type(settings.get("log_y", False)) is not bool:
        _error("INVALID_METRICS", "log_y must be a boolean.")
    if "x_range" in settings:
        bounds = settings["x_range"]
        if (not isinstance(bounds, list) or len(bounds) != 2
                or not all(type(x) in (int, float) and abs(x) <= sys.float_info.max for x in bounds)
                or bounds[0] >= bounds[1]):
            _error("INVALID_METRICS", "x_range requires two increasing finite numbers.")


def numpy_preview(path, settings, **options):
    """Open only the canonical regular file and map read failures for all clients."""
    try:
        if path.resolve(strict=True) != path:
            _error("SOURCE_MISSING", "The source file cannot be found.", 404)
        with open_preview(path) as stream:
            return arrays.preview(path, stream, settings, **options)
    except arrays.InvalidSlice as exc:
        _error("INVALID_NUMPY", str(exc))
    except FileNotFoundError:
        _error("SOURCE_MISSING", "The source file cannot be found.", 404)
    except ImportError:
        _error("NUMPY_UNAVAILABLE", "Install NumPy in the Chalkboard environment.", 422)
    except (OSError, ValueError, RuntimeError) as exc:
        _error("NUMPY_UNAVAILABLE", str(exc), 422)


def _validate_graph(graph, root):
    _fields(graph, {"kind", "title", "file", "rows", "x", "y", "color", "bins",
                    "expression", "min", "max", "numpy"}, "graph")
    kind = graph.get("kind")
    _string(graph.get("title", ""), "title", 160)
    if kind == "function":
        _fields(graph, {"kind", "title", "expression", "min", "max"}, "function")
        expression = _string(graph.get("expression"), "expression", 256)
        if not expression.strip():
            _error("INVALID_GRAPH", "Enter a function of x.")
        if _number(graph.get("min", -10), "min", -1e9, 1e9) >= _number(graph.get("max", 10), "max", -1e9, 1e9):
            _error("INVALID_GRAPH", "The domain must increase.")
        return
    if kind not in ("scatter", "line", "bar", "histogram", "box"):
        _error("INVALID_GRAPH", "Choose scatter, line, bar, histogram, box or function.")
    fields = {"kind", "title", "file", "rows", "x", "color", "numpy"}
    _fields(graph, fields | ({"bins"} if kind == "histogram" else {"y"}), "plot")
    if "bins" in graph:
        if type(graph["bins"]) is not int or not 1 <= graph["bins"] <= 200:
            _error("INVALID_GRAPH", "Use 1 to 200 bins.")
    channels = ["x"]
    if kind != "histogram":
        channels.append("y")
    if "color" in graph:
        channels.append("color")
    for channel in channels:
        if not _string(graph.get(channel), channel, 256).strip():
            _error("INVALID_GRAPH", "Choose a column for " + channel)
    if ("file" in graph) == ("rows" in graph):
        _error("INVALID_GRAPH", "Supply either file or rows.")
    if "file" in graph:
        path = Path(_string(graph["file"], "graph path", 4096))
        suffix = path.suffix.lower()
        if path.is_absolute() or suffix not in (".csv", *arrays.SUFFIXES) or ".." in path.parts or excluded_path(path):
            _error("INVALID_GRAPH", "Use a workspace-relative CSV or NumPy path.")
        try:
            source = (root / path).resolve(strict=True)
            if not source.is_relative_to(root) or excluded_path(source.relative_to(root)) or not source.is_file():
                _error("INVALID_GRAPH", "Choose a workspace file.")
            if suffix == ".csv" and ("numpy" in graph or source.stat().st_size > 1048576):
                _error("INVALID_GRAPH", "Choose a workspace CSV up to 1 MiB without NumPy settings.")
        except (OSError, RuntimeError):
            _error("INVALID_GRAPH", "Cannot open the linked graph source.")
        if suffix in arrays.SUFFIXES:
            if source.suffix.lower() != suffix:
                _error("INVALID_GRAPH", "Choose a matching NumPy file.")
            try:
                info = numpy_preview(source, graph.get("numpy", {}), metadata_only=True)
            except ChalkboardError as exc:
                _error("INVALID_GRAPH", exc.message)
            if error := arrays.plot_error(info):
                _error("INVALID_GRAPH", error)
            names = {"index", *(f"c{i}" for i in range(info["total_columns"]))}
            if any(graph[channel] not in names for channel in channels):
                _error("INVALID_GRAPH", "Use index or a data column in this NumPy slice.")
    else:
        if "numpy" in graph:
            _error("INVALID_GRAPH", "NumPy settings require a linked array file.")
        rows = graph["rows"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 10000:
            _error("INVALID_GRAPH", "Supply 1 to 10,000 rows.")
        for row in rows:
            if not isinstance(row, dict) or any(graph[c] not in row for c in channels):
                _error("INVALID_GRAPH", "Every row must contain the selected columns.")
            for key, cell in row.items():
                _string(key, "column", 256)
                if isinstance(cell, str):
                    _string(cell, "cell")
                elif cell is not None:
                    _number(cell, "cell", -1e308, 1e308)


def _atomic_text(path, encoded):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.read_text(encoding="utf-8") == encoded:
            return
    except (OSError, UnicodeError):
        pass
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".metadata-", suffix=".tmp", delete=False) as stream:
            name = stream.name
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def _atomic_json(path, value):
    _atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def _metadata(board):
    return {key: board[key] for key in ("id", "name", "description", "created_at", "updated_at", "revision")}


class Store:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.directory = self.root / ".chalkboard"
        self.db_path = self.directory / "state.sqlite3"
        self.sources = SourceTracker(self.root)

    @contextmanager
    def _connection(self, *, write=False):
        if not self.db_path.is_file():
            _error("NOT_INITIALIZED", "Run chalkboard init in this directory first.", 404)
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 1 and write:
                _error("SCHEMA_VERSION", "Run chalkboard init or chalkboard view to upgrade this workspace.", 409)
            if version not in (1, SCHEMA_VERSION):
                _error("SCHEMA_VERSION", "This board bundle uses an unsupported storage version.", 409)
            if version == SCHEMA_VERSION and self.sources.needs_setup(conn):
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    self._setup_tracking(conn)
            yield conn
        finally:
            conn.close()

    def _stored_path(self, path):
        return str(path.relative_to(self.root) if path.is_relative_to(self.root) else path)

    def _backup_v1(self):
        # The caller holds the write lock. Back up from a separate reader so
        # SQLite includes committed WAL pages without copying live DB files.
        with tempfile.NamedTemporaryFile(dir=self.directory, prefix="state-v1-", suffix=".sqlite3",
                                         delete=False) as backup:
            backup_path = backup.name
        with closing(sqlite3.connect(self.db_path)) as reader, closing(sqlite3.connect(backup_path)) as target:
            reader.backup(target)

    def _upgrade_v1(self, conn):
        for (name,) in conn.execute("SELECT name FROM boards").fetchall():
            row = self._row(conn, name)
            board, undo, redo = (json.loads(row[key]) for key in ("state", "undo", "redo"))
            for state in (board, *undo, *redo):
                for node in state["nodes"]:
                    source = node.get("source")
                    if source:
                        node.pop("expandable", None)
                        source["path"] = self._stored_path(Path(source["path"]))
                        conn.execute("INSERT OR IGNORE INTO source_ids VALUES (?, ?)",
                                     (source["path"], source["id"]))
            conn.execute("UPDATE boards SET state=?,undo=?,redo=? WHERE name=?",
                         (_json(board), _json(undo), _json(redo), name))

    def _setup_tracking(self, conn):
        existing = conn.execute("SELECT 1 FROM sqlite_master WHERE name='source_identity'").fetchone()
        self.sources.setup(conn)
        if existing:
            return
        # Older CSV graphs only saved a relative path. Bind those once, even
        # if the graph currently exists only in undo or redo history.
        for row in conn.execute("SELECT name,state,undo,redo FROM boards"):
            if not any('"graph"' in row[field] for field in ("state", "undo", "redo")):
                continue
            board, undo, redo = (json.loads(row[field]) for field in ("state", "undo", "redo"))
            changed = False
            for state in (board, *undo, *redo):
                for node in state["nodes"]:
                    if path := node.get("graph", {}).get("file"):
                        node["csv_id"] = self.sources.register(conn, str(Path(path)))
                        changed = True
            if changed:
                conn.execute("UPDATE boards SET state=?,undo=?,redo=? WHERE name=?",
                             (_json(board), _json(undo), _json(redo), row["name"]))

    def init(self):
        if not self.root.is_dir():
            _error("INVALID_DIRECTORY", "The working directory does not exist.", 404)
        self.directory.mkdir(mode=0o700, exist_ok=True)
        # Keep workspace state local even if the user initializes Git later.
        ignore = self.directory / ".gitignore"
        try:
            with ignore.open("x", encoding="utf-8") as stream:
                stream.write("*\n")
        except FileExistsError:
            # Preserve any workspace-specific ignore rules.
            if ignore.is_symlink() or not ignore.is_file():
                raise
        with closing(sqlite3.connect(self.db_path, timeout=15)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN IMMEDIATE")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, SCHEMA_VERSION):
                _error("SCHEMA_VERSION", "This board bundle uses an unsupported storage version.", 409)
            if version == 1:
                self._backup_v1()
            if version < SCHEMA_VERSION:
                conn.execute("CREATE TABLE IF NOT EXISTS boards (name TEXT PRIMARY KEY, state TEXT NOT NULL, undo TEXT NOT NULL DEFAULT '[]', redo TEXT NOT NULL DEFAULT '[]')")
                conn.execute("CREATE TABLE source_ids (path TEXT PRIMARY KEY, id TEXT NOT NULL)")
                if version == 1:
                    self._upgrade_v1(conn)
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self._setup_tracking(conn)
        return {"root": str(self.root), "directory": str(self.directory), "schema_version": SCHEMA_VERSION}

    def _project_metadata(self, board):
        # A failed cache export cannot turn an already committed command into an
        # apparent failure; get_board/list_boards attempt it again on the next read.
        try:
            _atomic_json(self.directory / "boards" / board["id"] / "metadata.json", _metadata(board))
        except OSError:
            pass

    def list_boards(self):
        with self._connection() as conn:
            boards = [json.loads(row["state"]) for row in conn.execute("SELECT state FROM boards ORDER BY name COLLATE NOCASE, name")]
        for board in boards:
            self._project_metadata(board)
        return [_metadata(board) for board in boards]

    def create_board(self, name):
        _name(name)
        timestamp = _now()
        board = {"id": "board_" + uuid.uuid4().hex, "name": name,
                 "description": "", "created_at": timestamp, "updated_at": timestamp,
                 "revision": 0, "nodes": []}
        try:
            with self._connection(write=True) as conn, conn:
                conn.execute("INSERT INTO boards(name,state) VALUES (?,?)", (name, _json(board)))
        except sqlite3.IntegrityError:
            _error("BOARD_EXISTS", f"A board named {name!r} already exists.", 409)
        self._project_metadata(board)
        return {**board, "can_undo": False, "can_redo": False}

    def _row(self, conn, name):
        _name(name)
        row = conn.execute("SELECT state,undo,redo FROM boards WHERE name=?", (name,)).fetchone()
        if row is None:
            _error("BOARD_NOT_FOUND", f"Board {name!r} does not exist.", 404)
        return row

    def get_board(self, name, *, node_id=None):
        with self._connection() as conn, conn:
            row = self._row(conn, name)
            board = json.loads(row["state"])
            if node_id is not None:
                board["nodes"] = self._ids(board, [node_id])
            if conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION:
                self.sources.refresh(conn, board["nodes"])
        self._project_metadata(board)
        return self._board_view(board, json.loads(row["undo"]), json.loads(row["redo"]))

    def get_node(self, name, node_id):
        return self.get_board(name, node_id=node_id)["nodes"][0]

    def command(self, name, command, expected_revision=None):
        with self._connection(write=True) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = self._row(conn, name)
            board, undo, redo = (json.loads(row[key]) for key in ("state", "undo", "redo"))
            if expected_revision is not None:
                if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
                    _error("INVALID_COMMAND", "expected_revision must be an integer.")
                if board["revision"] != expected_revision:
                    _error("STALE_REVISION", "The board changed. Reload its current state before retrying.", 409)
            _fields(command, {"op", "node", "id", "ids", "changes", "nodes", "description", "commands", "direction", "x", "y"}, "command")
            op = command.get("op")
            before = deepcopy(self._content(board))
            history_action = op in ("undo", "redo")
            if history_action:
                _fields(command, {"op"}, "command")
                source, target = (undo, redo) if op == "undo" else (redo, undo)
                if source:
                    board.pop("arrow_style", None)
                    board.update(source.pop())
            else:
                self._apply(conn, board, command)
                target = undo
            if self._content(board) != before:
                target.append(before)
                del target[:-HISTORY_LIMIT]
                if not history_action:
                    redo.clear()
                board["revision"] += 1
                board["updated_at"] = _now()
                conn.execute("UPDATE boards SET state=?,undo=?,redo=? WHERE name=?",
                             (_json(board), _json(undo), _json(redo), name))
        self.refresh_after_save(board["nodes"])
        self._project_metadata(board)
        return self._board_view(board, undo, redo)

    def refresh_after_save(self, nodes, *, replaced=False):
        # Never hold the layout write lock during a search, or report an
        # already committed edit as failed if the metadata refresh must retry.
        if not any("source" in node or "csv_id" in node for node in nodes):
            return
        try:
            with self._connection() as conn, conn:
                self.sources.refresh(conn, nodes, replaced=replaced)
        except sqlite3.Error:
            pass  # The next board read retries.

    def _board_view(self, board, undo, redo):
        if recent := arrows.recent_style(board, undo):
            board["arrow_style"] = recent
        # Older boards and their undo history can still carry retired fields.
        for node in board["nodes"]:
            if source := node.get("source"):
                path = self.root / source["path"]
                source.update(path=str(path), name=path.name)
                node["expandable"] = _refresh_source_type(node)
            else:
                node["expandable"] = False
            if node["type"] == "arrow":
                node.update(arrows.style(node))
            node.pop("csv_id", None)
            node.pop("lock_scale", None)
            node.pop("paper_grain", None)
            if "expanded" in node:
                node["expanded"].pop("font_size", None)
        return {**board, "can_undo": bool(undo), "can_redo": bool(redo)}

    @staticmethod
    def _content(board):
        return {"nodes": board["nodes"], "description": board["description"],
                "arrow_style": board.get("arrow_style")}

    def _ids(self, board, ids):
        if not isinstance(ids, list) or not ids or any(not isinstance(item, str) for item in ids):
            _error("INVALID_COMMAND", "ids must be a nonempty list of node IDs.")
        if len(ids) != len(set(ids)):
            _error("INVALID_COMMAND", "Node IDs must not be repeated.")
        index = {node["id"]: node for node in board["nodes"]}
        for identifier in ids:
            if identifier not in index:
                _error("NODE_NOT_FOUND", f"Node {identifier!r} does not exist.", 404)
        return [index[identifier] for identifier in ids]

    def _apply(self, conn, board, command):
        op = command.get("op")
        if op == "batch":
            _fields(command, {"op", "commands"}, "command")
            commands = command.get("commands")
            if not isinstance(commands, list) or not 1 <= len(commands) <= 500:
                _error("INVALID_COMMAND", "A batch must contain 1–500 commands.")
            for child in commands:
                if not isinstance(child, dict) or child.get("op") in ("batch", "undo", "redo"):
                    _error("INVALID_COMMAND", "Batches cannot contain batch, undo, or redo commands.")
                self._apply(conn, board, child)
            return
        elif op == "add":
            _fields(command, {"op", "node"}, "command")
            if len(board["nodes"]) >= MAX_NODES:
                _error("NODE_LIMIT", f"Boards support at most {MAX_NODES} nodes.")
            node = self._new_node(conn, command.get("node"))
            if any(existing["id"] == node["id"] for existing in board["nodes"]):
                _error("NODE_EXISTS", "A node with this ID already exists on the board.", 409)
            board["nodes"].append(node)
            if node["type"] == "arrow":
                board["arrow_style"] = arrows.style(node)
        elif op == "paste":
            self._paste(conn, board, command)
        elif op == "update":
            _fields(command, {"op", "id", "changes"}, "command")
            node = self._ids(board, [command.get("id")])[0]
            self._update(conn, node, command.get("changes"))
            if node["type"] == "arrow" and ARROW_STYLE.intersection(command["changes"]):
                board["arrow_style"] = arrows.style(node)
        elif op == "transform":
            _fields(command, {"op", "nodes"}, "command")
            entries = command.get("nodes")
            if not isinstance(entries, list) or not entries:
                _error("INVALID_COMMAND", "A transform needs a nonempty nodes list.")
            if any(not isinstance(entry, dict) for entry in entries):
                _error("INVALID_COMMAND", "Transform nodes must be objects.")
            nodes = self._ids(board, [entry.get("id") for entry in entries])
            for node, entry in zip(nodes, entries):
                _fields(entry, {"id", "x", "y", "width", "height"}, "transform")
                self._update(conn, node, {key: value for key, value in entry.items() if key != "id"})
        elif op in ("remove", "group", "ungroup", "collapse", "expand"):
            _fields(command, {"op", "ids"}, "command")
            nodes = self._ids(board, command.get("ids"))
            if op == "remove":
                ids = set(command["ids"])
                board["nodes"] = [node for node in board["nodes"] if node["id"] not in ids]
                self._clean_groups(board["nodes"])
            elif op == "group":
                if len(nodes) < 2:
                    _error("INVALID_COMMAND", "Select at least two nodes to group.")
                groups = {node.get("group_id") for node in nodes} - {None}
                selected_ids = {node["id"] for node in nodes}
                # Regrouping includes all members of existing selected groups.
                nodes = [node for node in board["nodes"] if node["id"] in selected_ids or node.get("group_id") in groups]
                group = "group_" + uuid.uuid4().hex
                for node in nodes:
                    node["group_id"] = group
            elif op == "ungroup":
                groups = {node.get("group_id") for node in nodes} - {None}
                for node in board["nodes"]:
                    if node.get("group_id") in groups:
                        node.pop("group_id", None)
            elif op == "collapse":
                eligible = [node for node in nodes if node.get("source") and not node["collapsed"]]
                for node in eligible:
                    self._collapse(node)
            else:
                eligible = [node for node in nodes if node["collapsed"] and node.get("source")
                            and _refresh_source_type(node)]
                if not eligible:
                    _error("UNSUPPORTED_ACTION", "No selected nodes can be expanded.")
                for node in eligible:
                    self._expand(node)
        elif op == "reorder":
            _fields(command, {"op", "ids", "direction"}, "command")
            self._ids(board, command.get("ids"))
            direction = command.get("direction")
            if direction not in ("up", "down", "front", "back"):
                _error("INVALID_COMMAND", "Reorder direction must be up, down, front, or back.")
            chosen = set(command["ids"])
            nodes = board["nodes"]
            if direction in ("front", "back"):
                selected = [n for n in nodes if n["id"] in chosen]
                others = [n for n in nodes if n["id"] not in chosen]
                board["nodes"] = others + selected if direction == "front" else selected + others
            elif direction == "up":
                for index in range(len(nodes) - 2, -1, -1):
                    if nodes[index]["id"] in chosen and nodes[index + 1]["id"] not in chosen:
                        nodes[index], nodes[index + 1] = nodes[index + 1], nodes[index]
            else:
                for index in range(1, len(nodes)):
                    if nodes[index]["id"] in chosen and nodes[index - 1]["id"] not in chosen:
                        nodes[index], nodes[index - 1] = nodes[index - 1], nodes[index]
        elif op == "describe":
            _fields(command, {"op", "description"}, "command")
            board["description"] = _string(command.get("description"), "description", 10000)
        else:
            _error("INVALID_COMMAND", f"Unknown operation: {op!r}.")

        if op in ("add", "update", "remove", "collapse", "expand", "transform", "paste"):
            changed = {node["id"]} if op in ("add", "update") else None
            _layout_arrows(board["nodes"], removed=command["ids"] if op == "remove" else (), changed=changed)

    @staticmethod
    def _clean_groups(nodes):
        counts = {}
        for node in nodes:
            group = node.get("group_id")
            if group:
                counts[group] = counts.get(group, 0) + 1
        for node in nodes:
            if counts.get(node.get("group_id"), 0) < 2:
                node.pop("group_id", None)

    def _paste(self, conn, board, command):
        _fields(command, {"op", "nodes", "ids", "x", "y"}, "command")
        entries = command.get("nodes")
        if not isinstance(entries, list) or not entries:
            _error("INVALID_COMMAND", "Paste needs a nonempty nodes list.")
        if len(board["nodes"]) + len(entries) > MAX_NODES:
            _error("NODE_LIMIT", f"Boards support at most {MAX_NODES} nodes.")
        ids = command.get("ids")
        if "ids" in command and (not isinstance(ids, list) or len(ids) != len(entries)):
            _error("INVALID_COMMAND", "Supply one new ID per pasted node.")
        used = {node["id"] for node in board["nodes"]}
        copies, groups = [], {}
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                _error("INVALID_COMMAND", "Copied nodes must be objects.")
            # Rebuild from validated fields. Discard old IDs and derived viewer metadata.
            spec = {k: v for k, v in entry.items() if k not in ("id", "group_id", "expanded", "expandable", "csv_version")}
            if spec.get("type") == "arrow":
                for field in ("x", "y", "width", "height", "points"):
                    spec.pop(field, None)
            if ids is not None:
                spec["id"] = ids[index]
            node = self._new_node(conn, spec, pasted=True)
            if node["id"] in used:
                _error("NODE_EXISTS", "A pasted node ID is already in use.", 409)
            used.add(node["id"])
            if "expanded" in entry:
                saved = entry["expanded"]
                _fields(saved, {"width", "height"}, "expanded")
                if "source" not in node:
                    _error("INVALID_NODE", "Only source nodes have expanded dimensions.")
                node["expanded"] = {k: _number(saved.get(k), k, MIN_DIMENSION, MAX_DIMENSION)
                                    for k in ("width", "height")}
            if "group_id" in entry:
                group = _string(entry["group_id"], "group_id")
                if group not in groups:
                    groups[group] = "group_" + uuid.uuid4().hex
                node["group_id"] = groups[group]
            copies.append(node)
        mapping = {entry["id"]: copy["id"] for entry, copy in zip(entries, copies)
                   if isinstance(entry.get("id"), str)}
        for node in copies:
            if node["type"] == "arrow":
                for key in arrows.ENDS:
                    point = node[key]
                    if lock := point.get("lock"):
                        if lock["id"] in mapping:
                            lock["id"] = mapping[lock["id"]]
                        else:
                            del point["lock"]
                            _endpoint(point)
        _layout_arrows(copies)
        for axis, size in (("x", "width"), ("y", "height")):
            center = _number(command.get(axis), axis, -MAX_COORD, MAX_COORD)
            low = min(n[axis] for n in copies)
            high = max(n[axis] + n[size] for n in copies)
            offset = center - (low + high) / 2
            for node in copies:
                node[axis] = _number(node[axis] + offset, axis, -MAX_COORD, MAX_COORD)
                if node["type"] == "arrow":
                    for key in arrows.ENDS:
                        node[key][axis] = _number(node[key][axis] + offset, axis, -MAX_COORD, MAX_COORD)
        self._clean_groups(copies)
        board["nodes"].extend(copies)

    def _new_node(self, conn, spec, *, pasted=False):
        allowed = NODE_CHANGES | {"id", "type", "file", "source"}
        if pasted:
            allowed.add("collapsed")
        _fields(spec, allowed, "node")
        spec = spec.copy()
        collapsed = spec.pop("collapsed", False)
        if type(collapsed) is not bool or (collapsed and "source" not in spec and "file" not in spec):
            _error("INVALID_NODE", "Only source nodes can be collapsed.")
        if "id" in spec:
            node_id = spec.pop("id")
            if not isinstance(node_id, str) or not re.fullmatch(r"node_[0-9a-f]{32}", node_id):
                _error("INVALID_NODE_ID", "Node IDs must be node_ followed by 32 lowercase hexadecimal characters.")
        else:
            node_id = "node_" + uuid.uuid4().hex
        source = None
        if pasted and "source" in spec:
            # A pasted reference keeps its canonical target, even if missing or
            # replaced by a symlink since copy. Never resolve it as a new path.
            reference = spec.pop("source")
            if not isinstance(reference, dict) or "file" in spec:
                _error("INVALID_NODE", "Supply one copied source reference.")
            path = self._stored_path(Path(_string(reference.get("path"), "file path", 10000)))
            source_id = reference.get("id")
            if not isinstance(source_id, str):
                _error("INVALID_SOURCE", "The copied source does not match this workspace.")
            row = conn.execute("SELECT id,path FROM source_locations WHERE id=? AND "
                               "(path=? OR EXISTS (SELECT 1 FROM source_alias WHERE id=? AND path=?))",
                               (source_id, path, source_id, path)).fetchone()
            if row is None:
                _error("INVALID_SOURCE", "The copied source does not match this workspace.")
            path = row["path"]
            kind, expandable = _source_type(Path(path), spec.get("type") == "folder")
            source = {"id": row["id"], "path": path, "name": (self.root / path).name}
        elif "file" in spec or "source" in spec:
            if "file" in spec and "source" in spec:
                _error("INVALID_NODE", "Use either file or source, not both.")
            if "source" in spec:
                _fields(spec["source"], {"path"}, "source")
                path = spec.pop("source").get("path")
            else:
                path = spec.pop("file")
            _string(path, "file path", 10000)
            if not path:
                _error("INVALID_SOURCE", "The file path must not be empty.")
            source_path = Path(path).expanduser()
            if not source_path.is_absolute():
                source_path = self.root / source_path
            try:
                source_path = source_path.resolve(strict=True)
                is_folder = source_path.is_dir()
                if not is_folder and not source_path.is_file():
                    _error("INVALID_SOURCE", "Only regular files and folders can be referenced.")
            except (OSError, RuntimeError):
                _error("SOURCE_NOT_FOUND", f"The source could not be opened: {path}.", 404)
            kind, expandable = _source_type(source_path, is_folder)
            path = self._stored_path(source_path)
            source_id = self.sources.register(conn, path)
            source = {"id": source_id, "path": path, "name": source_path.name}
        else:
            kind = spec.get("type", "text")
            if kind not in ("text", "shape", "graph", "arrow"):
                _error("INVALID_NODE", "File, image, PDF, PowerPoint, video, and folder nodes require a file path.")
            expandable = False
        spec.pop("type", None)
        node = {"id": node_id, "type": kind, "x": 0, "y": 0,
                "width": 16 if kind == "video" else 10 if kind != "shape" else 6,
                "height": 9 if kind == "video" else 2 if kind == "text" else 5 if kind == "shape" else 8,
                "font_size": 24, "font_family": "Helvetica", "color": "#292d2a",
                "fill": "transparent", "stroke_width": 2,
                "collapsed": bool(source and (collapsed or not expandable))}
        if kind == "arrow":
            node = dict(id=node_id, type=kind, color="#292d2a", stroke_width=2, collapsed=False,
                        head="solid", heads="end", double_headed=False, snake=False, bends=[])
        if kind in ("text", "shape"):
            node["text"] = ""
            node["font_color"] = "#292d2a"
            node["border_color"] = "transparent" if kind == "text" else "#292d2a"
            node["horizontal_align"] = "left" if kind == "text" else "center"
            node["vertical_align"] = "top" if kind == "text" else "middle"
        if kind == "pdf":
            node.update(width=18, height=27, page=1, pdf_view="page")
        if kind == "powerpoint":
            node.update(POWERPOINT_SIZE, slide=1, powerpoint_view="slide")
        if kind == "numpy":
            node.update(NUMPY_SIZE, numpy={})
            # A copied reference may have gone missing. Keep its slice without
            # reading the original file or following a replacement symlink.
            if pasted and "numpy" in spec:
                try:
                    arrays.validate(spec["numpy"])
                except arrays.InvalidSlice as exc:
                    _error("INVALID_NUMPY", str(exc))
                node["numpy"] = spec.pop("numpy")
        if kind in METRIC_TYPES:
            node.update(METRIC_SIZE, metrics={})
        if kind == "graph":
            if "graph" not in spec:
                _error("INVALID_GRAPH", "Supply a graph recipe.")
            node.update(width=18, height=12)
        if kind == "shape":
            node["shape"] = "rectangle"
            if spec.get("shape", "rectangle") == "rectangle":
                node["fill"] = "#ffffff"
        if source:
            node["source"] = source
        if node["collapsed"]:
            node.update(width=COLLAPSED_WIDTH, height=COLLAPSED_HEIGHT)
        # A snapshot includes the default color even for files and graphs.
        # Reapplying it as a style command would add font and border overrides.
        if pasted and kind not in ("text", "shape") and spec.get("color") == node["color"]:
            del spec["color"]
        self._update(conn, node, spec, creating=True)
        return node

    def _update(self, conn, node, changes, creating=False):
        _fields(changes, NODE_CHANGES, "changes")
        if node["type"] == "file" and changes.keys() & {"slide", "powerpoint_view", "numpy"}:
            _refresh_source_type(node)
        if node["type"] == "arrow":
            changes = deepcopy(changes)
            _update_arrow(node, changes, creating)
        elif changes.keys() & ARROW_FIELDS:
            _error("INVALID_NODE", "Arrow settings require an arrow node.")
        # Changes replace whole fields, so old geometry and crop need only a shallow copy.
        previous = node.copy()
        for key, value in changes.items():
            if key in ("x", "y"):
                _number(value, key, -MAX_COORD, MAX_COORD)
            elif key in ("width", "height"):
                _number(value, key, MIN_DIMENSION, 2*MAX_COORD if node["type"] == "arrow" else MAX_DIMENSION)
            elif key == "pdf_view":
                if node["type"] != "pdf" or value not in ("page", "scroll"):
                    _error("INVALID_NODE", "PDF view must be page or scroll on a PDF node.")
            elif key == "page":
                if node["type"] != "pdf" or type(value) is not int or not 1 <= value <= 2**31 - 1:
                    _error("INVALID_NODE", "PDF page must be an integer from 1 to 2147483647.")
            elif key == "powerpoint_view":
                if node["type"] != "powerpoint" or value not in ("slide", "scroll"):
                    _error("INVALID_NODE", "PowerPoint view must be slide or scroll on a PowerPoint node.")
            elif key == "slide":
                if node["type"] != "powerpoint" or type(value) is not int or not 1 <= value <= 2**31 - 1:
                    _error("INVALID_NODE", "PowerPoint slide must be an integer from 1 to 2147483647.")
            elif key == "numpy":
                if node["type"] != "numpy":
                    _error("INVALID_NUMPY", "NumPy settings require an array node.")
                if value != {}:
                    numpy_preview(self.root / node["source"]["path"], value, metadata_only=True)
            elif key == "metrics":
                if node["type"] == "file":
                    _refresh_source_type(node)
                if node["type"] not in METRIC_TYPES:
                    _error("INVALID_METRICS", "Metric settings require a TensorBoard or W&B log.")
                _validate_metrics(value)
            elif key == "graph":
                if node["type"] != "graph":
                    _error("INVALID_GRAPH", "Only graph nodes accept a graph recipe.")
                _validate_graph(value, self.root)
                node.pop("csv_id", None)
                if "file" in value:
                    node["csv_id"] = self.sources.register(conn, str(Path(value["file"])))
            elif key == "font_size":
                _number(value, key, 1, 10000)
            elif key == "stroke_width":
                _number(value, key, 0, 20)
            elif key == "text":
                if node["type"] not in ("text", "shape"):
                    _error("UNSUPPORTED_ACTION", "File contents cannot be changed through board state.")
                _string(value, key)
            elif key == "auto_size":
                if node["type"] != "text" or type(value) is not bool:
                    _error("INVALID_NODE", "auto_size must be a boolean on a text node.")
            elif key == "shape":
                if node["type"] != "shape" or value not in ("rectangle", "ellipse", "diamond"):
                    _error("INVALID_NODE", "shape must be rectangle, ellipse, or diamond on a shape node.")
            elif key in TEXT_FLAGS:
                if node["type"] not in ("text", "shape") or type(value) is not bool:
                    _error("INVALID_NODE", f"{key} must be a boolean on a text or shape node.")
            elif key == "border_style":
                if node["type"] not in ("text", "shape") or value not in ("solid", "dashed", "dotted"):
                    _error("INVALID_NODE", "border_style must be solid, dashed, or dotted on a text or shape node.")
            elif key == "fill_style":
                if node["type"] != "shape" or value not in ("solid", "striped", "cardstock"):
                    _error("INVALID_NODE", "fill_style must be solid, striped, or cardstock on a shape node.")
            elif key == "rounded":
                if changes.get("shape", node.get("shape")) != "rectangle" or type(value) is not bool:
                    _error("INVALID_NODE", "rounded must be a boolean on a rectangle.")
            elif key in ("horizontal_align", "vertical_align"):
                choices = ("left", "center", "right") if key == "horizontal_align" else ("top", "middle", "bottom")
                if node["type"] not in ("text", "shape") or value not in choices:
                    _error("INVALID_NODE", f"{key} must be one of {choices} on a text or shape node.")
            elif key in ("color", "fill", "font_color", "border_color"):
                if not isinstance(value, str) or not (re.fullmatch(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})", value) or key in ("fill", "border_color") and value == "transparent"):
                    _error("INVALID_NODE", f"{key} must be a hex color.")
            elif key == "font_family":
                _string(value, key, 200)
            elif key == "crop":
                if node["type"] != "image":
                    _error("UNSUPPORTED_ACTION", "Only image nodes can be cropped.")
                _fields(value, {"x", "y", "width", "height"}, "crop")
                if set(value) != {"x", "y", "width", "height"}:
                    _error("INVALID_NODE", "crop needs x, y, width, and height.")
                for part in value:
                    _number(value[part], "crop." + part, 0 if part in ("x", "y") else 0.001, 1)
                if value["x"] + value["width"] > 1.000001 or value["y"] + value["height"] > 1.000001:
                    _error("INVALID_NODE", "Crop must remain within the image.")
            node[key] = deepcopy(value)
            if key == "color" and node["type"] != "arrow":
                # Backward-compatible shorthand; new callers can style each channel independently.
                if "font_color" not in changes:
                    node["font_color"] = value
                if "border_color" not in changes:
                    node["border_color"] = value
        if "shape" in changes and node["shape"] != "rectangle":
            node.pop("rounded", None)
        # Moves may send the unchanged dimensions. Only a resize fixes the
        # box, unless the editor explicitly supplied its measured size.
        if (node.get("auto_size") and "auto_size" not in changes
                and any(node[k] != previous[k] for k in ("width", "height"))):
            node["auto_size"] = False
        crop_changed = "crop" in changes and changes["crop"] != previous.get("crop", {"x": 0, "y": 0, "width": 1, "height": 1})
        crop_reframe = crop_changed and "width" in changes and "height" in changes
        if creating and node["type"] == "image" and not node["collapsed"]:
            node.update(self._image_size(node, changes))
        if (not creating and not crop_reframe and node["type"] in ("image", "video")
                and not node["collapsed"] and ("width" in changes or "height" in changes)):
            # Normal media resizing preserves proportions. A changed crop may
            # reframe both dimensions to its source ROI while keeping pixel scale.
            # One dimension alone still uses the normal proportional resize rule.
            ratio = previous["width"] / previous["height"]
            if "height" not in changes:
                node["height"] = node["width"] / ratio
            elif "width" not in changes:
                node["width"] = node["height"] * ratio
            elif not math.isclose(node["width"] / node["height"], ratio, rel_tol=1e-4):
                _error("INVALID_GEOMETRY", f"{node['type'].capitalize()} resize must preserve its aspect ratio.")
            _number(node["width"], "width", MIN_DIMENSION, MAX_DIMENSION)
            _number(node["height"], "height", MIN_DIMENSION, MAX_DIMENSION)
        if node.get("source") and not node["collapsed"] and not crop_reframe and min(node["width"], node["height"]) < 1:
            # Keep the geometry from before this command, not the invalid tiny view.
            self._collapse(node, previous if not creating else None)

    @staticmethod
    def _collapse(node, previous=None):
        saved = previous or node
        node["expanded"] = {"width": saved["width"], "height": saved["height"]}
        center_x = node["x"] + node["width"] / 2
        center_y = node["y"] + node["height"] / 2
        node.update(collapsed=True, width=COLLAPSED_WIDTH, height=COLLAPSED_HEIGHT,
                    x=center_x - COLLAPSED_WIDTH / 2, y=center_y - COLLAPSED_HEIGHT / 2)

    def _image_size(self, node, supplied):
        # Two explicit dimensions can intentionally contain margins.
        if "width" in supplied and "height" in supplied:
            return {}
        path = self.root / node["source"]["path"]
        try:
            if path.resolve(strict=True) != path or path.stat().st_size > IMAGE_LIMIT:
                return {}
            with open_preview(path) as stream:
                size = display_size(path, stream)
        except (OSError, RuntimeError, ChalkboardError):
            return {}
        if not size:
            return {}
        width, height = size
        if crop := node.get("crop"):
            width *= crop["width"]
            height *= crop["height"]
        ratio = width / height
        if "width" in supplied:
            return {"height": _number(node["width"] / ratio, "height", MIN_DIMENSION, MAX_DIMENSION)}
        if "height" in supplied:
            return {"width": _number(node["height"] * ratio, "width", MIN_DIMENSION, MAX_DIMENSION)}
        # Fit inside 10 x 8. Keep the short side of panoramas above the collapse threshold.
        if ratio > MAX_DIMENSION or 1 / ratio > MAX_DIMENSION:
            return {}
        if ratio >= 10 / 8:
            return {"width": max(10, ratio), "height": max(1, 10 / ratio)}
        return {"width": max(1, 8 * ratio), "height": max(8, 1 / ratio)}

    def _expand(self, node):
        default = POWERPOINT_SIZE if node["type"] == "powerpoint" else {"width": 12, "height": 8}
        if node["type"] == "numpy":
            default = NUMPY_SIZE
        if node["type"] in METRIC_TYPES:
            default = METRIC_SIZE
        if node["type"] == "image" and "expanded" not in node:
            default = self._image_size(node, {}) or {"width": 10, "height": 8}
        saved = node.get("expanded", default)
        center_x = node["x"] + node["width"] / 2
        center_y = node["y"] + node["height"] / 2
        width, height = max(1, saved["width"]), max(1, saved["height"])
        node.update(collapsed=False, width=width, height=height,
                    x=center_x - width / 2, y=center_y - height / 2)
