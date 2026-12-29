# Prototype 0.1

## Scope and architecture

The first prototype delivers the real CLI and a local browser canvas. It uses Python 3.10+ standard-library modules (`argparse`, `sqlite3`, `http.server`) and plain browser JavaScript/CSS. There are no runtime dependencies, no frontend build, and no platform-specific file APIs. Linux execution is validated; macOS and Windows validation remains pending.

The globally installed package or this repository's development launcher supplies the executable code and web assets. The per-directory `.chalkboard/` folder currently holds state and metadata. A self-contained program bundle inside `.chalkboard/` remains a packaging task. See the root [README](../README.md) for running through SSH from a Mac.

## Implemented domain decisions

- Initialization is idempotent and creates no default board. `new NAME` creates a board and opens a local server unless `--no-open` is supplied. Repeated names are rejected.
- Board names are case-sensitive, 1–80 characters, begin with a letter or digit, and permit spaces, dots, underscores, and hyphens thereafter. Board-specific machine commands require `--board NAME`.
- Node coordinates use the top-left corner. One lattice unit is 24 CSS pixels at zoom 1. The initial world origin is centered in the viewport. The canvas and SVG snapshots are plain white with no visible lattice or origin marker; the coordinate system is unchanged.
- SQLite is authoritative for all committed board content, revisions, and up to 100 undo/redo states. Each command or batch is one transaction. A failed batch leaves no partial changes.
- `.chalkboard/boards/<board-id>/metadata.json` is a derived, regenerable projection of metadata stored in SQLite. Editing that file does not edit the board. This keeps one transactional authority for state and descriptions.
- Undo history persists across sessions. New effective commands clear redo. Revisions increase on effective changes, including undo/redo. No-op commands do not increment the revision.
- Images and videos scale proportionally. All other nodes use window resizing, including in mixed selections. Text file previews and shape labels fit automatically when their windows get too small.
- Groups are flat. Grouping nodes in existing groups merges all members. Ungrouping any member dissolves its group. Removal clears singleton group relationships.
- File references store absolute resolved paths. Node IDs remain stable independently of the path, but automatic rename/move tracking is deferred.
- MP4, M4V, MOV and WebM nodes start paused and use browser decoding. Click to toggle playback or hover to play, pause and seek. Playback position is local to each player. The viewer streams byte ranges for seeking.
- Supported images are PNG/JPEG/GIF/WebP/BMP. Other text-like extensions and selected conventional filenames receive read-only UTF-8 previews; unsupported files and folders begin collapsed.
- Collapse starts at 10 by 2 lattice units. Explicit expansion restores saved dimensions around the current center. Shrinking below one world unit stores the prior command's expanded dimensions before collapse. Crop reframing stays expanded, including small selected regions, subject to the minimum geometry bounds.
- Source content has no write operation. Board text, shapes, and image crop settings are presentation state only.

## API and concurrent editing

The CLI and HTTP service use `Store.command`. Mutating UI requests can include `expected_revision`; stale requests fail with `STALE_REVISION`. SQLite serializes writers across CLI and server processes. The UI polls the current board while idle to observe external command changes.

HTTP serves a single loopback port and requires a random per-server session token. The initial token URL exchanges it for an HttpOnly, SameSite=Lax cookie. Cookie names include the server port to allow multiple local servers. Host checks and Origin checks reject unexpected hosts and cross-site mutations; responses disable caching and set a restrictive content security policy. Local-only viewing remains the default. `view/new --tunnel` can start a temporary token-authenticated Cloudflare preview with an exact allowed public origin and secure HTTPS cookies; see [REMOTE_PREVIEWS.md](REMOTE_PREVIEWS.md). Managed `--background` previews persist beyond the launching terminal and have `preview status/stop` lifecycle commands. A permanent remote deployment remains undecided.

The authenticated Finder-style picker browses the workspace and its subdirectories only, including selectable folder nodes and breadcrumb navigation. Paths escaping the workspace (including symlink targets) are rejected. Explicit external references remain available through the CLI. Committed source previews resolve node IDs. To show content before a pending add is saved, the authenticated `/api/file-preview` endpoint also accepts a workspace file path; it rejects paths outside the workspace, private application folders, unsupported file types, and nonregular files. Text previews are capped at 1 MB and images at 32 MB. Referenced content is never copied into the board database or metadata exports.

`GET /api/board?board=NAME` returns full committed state with source availability/version annotations. `POST /api/command?board=NAME` accepts the shared command object. The CLI `command` accepts a JSON argument, `@file`, or `-` for stdin. Supported operations are `add`, `update`, `transform`, `remove`, `group`, `ungroup`, `collapse`, `expand`, `describe`, `reorder`, `undo`, `redo`, and `batch`. Node-array order is back-to-front; reorder accepts `up`, `down`, `front`, or `back` and preserves the selected nodes' relative order. Batches permit 1–500 ordered commands; nested batches and history operations inside batches are rejected. Generated node IDs are available in the resulting state. Callers can optionally supply a valid stable node ID when adding a node; later commands in the same atomic batch may refer to that explicit ID.

Structural snapshots contain full persisted board state, geometry conventions, and current source availability. Selection, focus, and camera are viewer-local and are not persisted. Visual SVG snapshots fit all nodes and provide an approximate static rendering; they do not capture live editors or text file preview contents and currently do not reproduce shape text wrapping; exports containing cropped images are explicitly refused. They may embed referenced raster images in the user-requested output, which must be outside `.chalkboard/`. Snapshot commands refuse existing output paths and current board source paths. PNG capture is deferred.

## Limits and follow-up

Read-only Word and Excel nodes use a dependency-free Office preview adapter. It reads selected entries from `.docx` and `.xlsx` files and sends structured preview data through the authenticated source routes. Word renders body text, basic formatting, and tables. Excel fetches the selected worksheet on demand and shows up to 200 rows and 40 columns. Excel uses saved cell values and displays formula text when the workbook lacks a saved result. Preview limits are 32 MB per file and 4 MB per XML part. Layout fidelity, worksheet number formats, charts, embedded media, formula recalculation, and legacy `.doc`/`.xls` support remain future work.

Safe writable Word/Excel integration requires selecting document engines and verifying round-trip fidelity. Unsupported files stay as reference cards. Source freshness uses periodic metadata checks and browser reloads. Source renames/moves, cross-volume identity, relinking, and race-safe file writes remain follow-up work.

The viewer supports trackpad and mouse input with browser APIs. Actual Safari/macOS trackpad behavior needs the owner's validation. System font fallbacks are used; Excalifont assets and Helvetica redistribution are deferred. There is no native desktop file picker and browser file drops do not upload files or provide trustworthy server paths.

Image crop data can be changed using the integrated Crop toolbar action and direct canvas crop handles (also available from a single-image context menu) or `nodes update --changes` using normalized `crop: {x,y,width,height}`. Re-entering crop keeps the current source pixel scale and reveals previously hidden margins around the visible region. Applying a changed crop updates the crop and node bounds atomically without rescaling the source; cancel is unchanged. Cropping changes presentation only, with undo support; the SVG export still refuses cropped images. Text/shapes have independent `font_color`, `border_color`, and `fill`, plus `horizontal_align` and `vertical_align`. Legacy `color` remains a shorthand that sets font and border together. Non-image nodes resize independently along each axis; images retain proportions. T arms click-to-place text; shape tools arm drag-to-create. Preview body dragging moves its node, while native scrollbars and wheel events scroll content that actually overflows in the gesture direction. When the preview fits, wheel events pan the board instead. New node frames and deletions appear locally before save acknowledgment, with stable client-created IDs, queued commands, and failure reconciliation. Acknowledgments rebase remaining optimistic operations so an older response cannot resurrect a deleted node or overwrite a later move. A failed save restores acknowledged state and retains the failure indicator. Shape creation renders the actual shape during the drag.

Undo history stores complete board states up to a limit. This is deliberately simple for a small prototype; large-board memory, storage, and latency budgets are not yet established. Autosaving local board changes uses optimistic UI updates with backend acknowledgments; unsuccessful commands display an error and reconcile with the committed board.


## Markdown prototype

Expanded .md nodes load local markdown-it, with KaTeX for math and highlight.js for fenced languages. Relative raster images resolve within the workspace. HTML is escaped and links are displayed as text. Double-click for a plain textarea with native undo. Escape and outside clicks save and exit. Ctrl/Cmd-S saves in place. Board undo excludes file writes.

The authenticated viewer posts a committed node ID, SHA-256 of the loaded bytes and replacement text to /api/markdown. Workspace UTF-8 files up to 1 MiB with uniform LF or CRLF endings are supported. The server preserves the BOM and permission bits, serializes viewer writes per process, rechecks the source and replaces it via a temporary sibling. Uncoordinated external writers can still race the final check. Hard links and read-only files are refused. Conflicts keep a browser-local draft until copied or explicitly discarded. Drafts do not survive a page reload.

## Graphs

Click **Add graph** to type or paste a table with headers, link a workspace CSV
by relative path, or enter a function. Double-click a plot to edit it with a
live preview. Each node holds one plot recipe. Scatter, line, histogram, box
and function plots use locally bundled Observable Plot 0.6.17 and D3 7.9.0.
The browser scales the SVG with the camera and recomputes axes on resize.
Structural snapshots include the recipe. CLI SVG snapshots show graph labels.
See [graph commands](AGENT_API.md#graph-nodes) for limits and examples.
