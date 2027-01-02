# Prototype 0.1

## Scope and architecture

The first prototype delivers the real CLI and a local browser canvas. It uses Python 3.10+ standard-library modules (`argparse`, `sqlite3`, `http.server`) and plain browser JavaScript/CSS. Pillow and pillow-heif provide image dimensions and HEIC decoding. NumPy 1.24+ provides array views and plot data. The frontend requires no build step. Linux uses an optional `statx` lookup for file creation time. macOS uses Core Foundation file bookmarks when available. Linux execution is validated. macOS and Windows validation remains pending.

The installed package or development checkout supplies the executable code, web assets and [client guide](../chalkboard/AGENTS.md). The Codex and Claude Code skills read the guide by running `chalkboard guide`. Each `.chalkboard/` holds local state, metadata and runtime records. See [Updates and releases](UPDATES.md) for the upgrade workflow and release checklist, and the [README](../README.md) for running through SSH from a Mac.

`chalkboard init` creates `.chalkboard/.gitignore` with `*` if missing, even outside a Git repository. The rule covers the ignore file itself and all untracked workspace state. Chalkboard preserves existing ignore files and never modifies the Git index. In initialized workspaces, `view` and `new` run the same maintenance before opening or creating the board.

Storage version 2 keeps canonical local targets relative to the workspace and external targets absolute. The source ID table preserves shared identities across moves, boards, and history. Clients receive absolute paths resolved from the current root. The version 1 upgrade holds a SQLite write lock, saves a consistent backup in `.chalkboard/state-v1-*.sqlite3`, and converts boards and both history stacks in one transaction without changing board revisions. Run it before relocating the workspace. An absolute path outside the current root cannot be distinguished from an intentional external reference. Version 1 remains readable for inspection and stopping old previews. Stop old viewers before upgrading.

## Implemented domain decisions

- See the [client guide](../chalkboard/AGENTS.md) for board lifecycle, node semantics, API calls, preview limits, and snapshot formats.
- The browser lays out nodes once at 4× and transforms the world for camera movement. Pointer and wheel updates share one animation frame. Panning leaves node content and selection elements mounted. Chromium and WebKit preview scrollbars use a fixed 12 CSS pixels in node coordinates, so the gutter scales with the node and zooming preserves document line breaks.
- Node coordinates use the top-left corner. One lattice unit is 24 CSS pixels at zoom 1. The initial world origin is centered in the viewport. The canvas and SVG snapshots are plain white with no visible lattice or origin marker; the coordinate system is unchanged.
- The [minimap](VISUAL_DESIGN.md#canvas-and-coordinates) starts closed in each tab. Pan and zoom move the viewport marker over cached silhouettes. Node changes redraw them at most once per animation frame. Agents can inspect node geometry with `chalkboard snapshot --board NAME --json`. Camera and minimap visibility are local to the viewer. A future viewer command such as `set_view` with `minimap: true` could control visibility in a specific tab.
- SQLite is authoritative for all committed board content, revisions, and up to 100 undo/redo states. Each command or batch is one transaction. A failed batch leaves no partial changes.
- `.chalkboard/boards/<board-id>/metadata.json` is a derived, regenerable projection of metadata stored in SQLite. Editing that file does not edit the board. This keeps one transactional authority for state and descriptions.
- New images fit their oriented pixel dimensions inside 10 × 8 units, enlarging extreme panoramas to keep the short side at least one unit. A single supplied dimension sets the scale. Two supplied dimensions and saved frames retain their layout. HEIC and HEIF previews use the primary photo, converted to JPEG in memory for the viewer and SVG export. The 32 MiB source limit applies to all image previews and HEIF decoding is limited to 64 megapixels.
- Images and videos scale proportionally. Other nodes use window resizing. Text previews, fixed text boxes and shape labels fit automatically when their windows get too small.
- MP4, M4V, MOV and WebM nodes start paused and use browser decoding. Click to toggle playback or hover to play, pause and seek. Playback position is local to each player. The viewer streams byte ranges for seeking.
- Board text, shapes, [arrows](NODE_TYPES.md#board-owned-arrows) and image crops are presentation state. The Markdown editor writes to the referenced file.

## Cardstock rendering

A browser worker generates the sheet in board coordinates. At 240 × 180 px it requests 105 subdivisions, scaling with the square root of area up to 384. Each facet edge splits at neighboring crease endpoints. The renderer samples one two-octave displacement field along those segments and fits quadratic curves through their displaced midpoints. Both sides of a fold follow the same curve. Facet gradients and tapered valley shadows use vector paths clipped to the irregular outline.

The worker keeps up to 64 recent subdivisions independent of color. The viewer caches up to 64 SVG images or 8 MiB of encoded image data. Zoom scales the same paths up to 400% without requesting another sheet. Static SVG snapshots preserve stripes and use the base color for cardstock. JSON preserves the settings. See the [browser checks](../tests/README.md#browser-checks) for the worker benchmark.

## API and concurrent editing

The CLI and HTTP viewer share `Store.command`. SQLite serializes writers across processes. The viewer polls while idle for external edits. Source paths resolve on the server, and referenced contents stay out of board storage.

The loopback server uses a random session token, port-specific cookies, Host and Origin checks, and a restrictive content security policy. See [remote previews](REMOTE_PREVIEWS.md) for tunnel setup and lifecycle.

## Limits and follow-up

The PDF viewer loads the locally bundled PDF.js 4.10.38 module and worker on demand. Page view renders a single page. Continuous scroll view reserves space for all pages and renders the visible pages and one neighbor on either side. Each canvas has a maximum long edge of 2048 pixels. There is no text selection, form interaction or password entry. The server serves up to 64 MiB per file and leaves page counting to the browser. SVG snapshots show the filename and requested page.

PowerPoint nodes request individual slides from the local `.pptx` package in presentation order. Slide view fits a single slide to the window. Scroll view shares the PDF viewer’s vertical layout and loads only visible slides and one neighbor on each side. The Office preview limits apply. Each slide can include up to 12 MiB of embedded PNG, JPEG and GIF data, 1,000 elements, 2,000 paragraphs and 10,000 runs. External links are ignored. The viewer approximates master and layout placeholders, theme colors, text, common shapes, pictures and basic tables. Complex drawing effects, charts, SmartArt, transitions, animations, audio, video and legacy `.ppt` files are unsupported. The browser cancels superseded requests when stepping quickly.

Read-only Word and Excel nodes use a dependency-free Office preview adapter. It reads selected entries from `.docx` and `.xlsx` files and sends structured preview data through the authenticated source routes. Word renders body text, basic formatting, and tables. Excel fetches one worksheet on demand. Layout fidelity, worksheet number formats, charts, embedded media, formula recalculation, and legacy `.doc`/`.xls` support remain future work.

Safe writable Word/Excel integration requires selecting document engines and verifying round-trip fidelity. Unsupported files stay as reference cards. Periodic metadata checks [recover same-filesystem moves and renames](ARCHITECTURE.md#source-changes-and-identity) within the workspace, including after a restart. Cross-volume identity, manual relinking and race-safe file writes remain follow-up work.

The viewer supports trackpad and mouse input with browser APIs. Actual Safari/macOS trackpad behavior needs the owner's validation. Text and shape labels can use the bundled [Excalifont Regular](../chalkboard/web/vendor/Excalifont-LICENSE.txt). Other menu fonts rely on system availability. There is no native desktop file picker and browser file drops do not upload files or provide trustworthy server paths.

Image cropping uses toolbar and canvas controls. Press T and click for a growing note or drag for a fixed text box. Drag with a shape tool to draw its bounds. Preview body dragging moves its node, while native scrollbars and wheel events scroll content that actually overflows in the gesture direction. When the preview fits, wheel events pan the board instead. New node frames and deletions appear locally before save acknowledgment, with stable client-created IDs, queued commands, and failure reconciliation. Acknowledgments rebase remaining optimistic operations so an older response cannot resurrect a deleted node or overwrite a later move. A failed save restores acknowledged state and retains the failure indicator. Shape creation renders the actual shape during the drag.

Undo history stores complete board states up to a limit. This is deliberately simple for a small prototype; large-board memory, storage, and latency budgets are not yet established. Autosaving local board changes uses optimistic UI updates with backend acknowledgments; unsuccessful commands display an error and reconcile with the committed board.

## Find in the viewer

[Find](INTERACTIONS.md#find-text) searches board text, shape labels, text and code previews, rendered Markdown, Word body and table text, visible Excel worksheets, PowerPoint slide text, PDF text and the current page of each NumPy view. It searches an open Markdown draft without saving it. PDF.js supplies page text and coordinates. Highlight positions inside a run are estimated from font metrics. Scanned images have no OCR. Word, Excel and text files use the same bounds as their previews, including 200 rows by 40 columns per visible worksheet. Hidden worksheets and unsupported content are omitted.

The viewer exposes [search and navigation](../chalkboard/AGENTS.md#find-text-in-a-viewer) to browser automation. Search reads each instance independently, including separate views of one file. It stores no search index or copies of source files on disk. A shell-only agent can inspect board labels and source previews, but cannot move another viewer's camera. A future read-only `chalkboard find --board NAME --query TEXT` could return the same snippets without requiring a browser.

## Markdown prototype

Expanded .md nodes load local markdown-it, with KaTeX for math and highlight.js for fenced languages. Relative raster images resolve within the workspace. HTML is escaped and links are displayed as text. Double-click for a plain textarea with native undo. Escape and outside clicks save and exit. Ctrl/Cmd-S saves in place. Board undo excludes file writes.

The [Markdown save contract](../chalkboard/AGENTS.md#source-previews-and-markdown-saves) covers version checks and file eligibility. The server preserves the BOM and permission bits, serializes viewer writes per process, rechecks the source and replaces it via a temporary sibling. Uncoordinated external writers can still race the final check. Conflicts keep a browser-local draft until copied or explicitly discarded. Drafts do not survive a page reload.

## NumPy arrays

The header shows the array shape and data type. For `.npz` archives, choose an **Array** to load its default view. For rank three and up, use **Rows** and **Columns** at the bottom left. D1 denotes the first dimension, D2 the second and so on. Choosing the other displayed dimension swaps the axes. A newly fixed dimension starts at zero. Enter an integer within the gray range for each fixed dimension and press Enter or leave the field to apply it. Escape restores the previous index.

Page through the table in blocks of up to 128 rows and 32 columns. Row and column labels start at zero. Paging affects only the viewer. Numeric cells use up to five significant digits and Python-style scientific notation when needed. If a replacement file no longer supports the saved view, **Reset slice** clears the node's array and index choices.

The reader checks the NumPy header before decoding the selected array and never loads pickled objects. The file and selected uncompressed archive member are each limited to 64 MiB. See the [client guide](../chalkboard/AGENTS.md#numpy-nodes) for data types, limits, slice commands and preview results.

## Graphs

Click **Add graph** to type or paste a table with headers, link a workspace CSV
or NumPy file by relative path, or enter a function. You can also [drag a file
from the board onto **Add graph**](INTERACTIONS.md#linking-a-file-to-a-graph).
Double-click a saved plot to edit it with a live preview.

**Link NumPy** accepts a real numeric or boolean slice with up to 10,000 rows
and 64 columns. Choose the archive member, axes and fixed indices in the graph
editor. Columns are named `c0`, `c1`, and so on. A vector defaults to `index`
against `c0`, and a matrix with at least two columns defaults to `c0` against
`c1`. Graphs read the source values independently of the display rounding.

Choose **Bar plot** for one vertical bar per X label, in first appearance order.
Chalkboard sums numeric Y values for repeated labels. For example, two rows
with East and values 3 and 5 give East a bar of height 8. Choose **Color** to
stack the totals by category. Positive and negative totals extend from zero
in opposite directions. Numeric X labels such as `01` and `1` stay distinct.

Each node holds one plot recipe. Scatter, line, bar, histogram, box and
function plots use locally bundled Observable Plot 0.6.17 and D3 7.9.0.
The browser scales the SVG with the camera and recomputes axes on resize.
Structural snapshots include the recipe. CLI SVG snapshots show graph labels.
See [graph commands](../chalkboard/AGENTS.md#graph-nodes) for limits and examples.

## Training logs

Use the file picker to add a TensorBoard event file, a W&B run file or a legacy W&B history file. Each node shows a single local file. Arrange runs side by side or duplicate a node for independent views of a run. Choose **Metrics** or double-click to search tags, overlay up to eight curves on one scale, or choose **Only** for a single curve. Click a color swatch to change it. The legend shows the latest raw values for the whole run. Hover the plot to inspect each curve’s nearest visible sample.

**Smoothing** weights the previous exponential average from 0 to 0.99. A faint raw line stays visible. **Time** uses elapsed seconds from the earliest available timestamp. **Log Y** omits nonpositive values. Activate the magnifier and drag across the chart to zoom on the horizontal axis. The vertical scale fits the chosen samples. Reset zoom or switch horizontal axes to follow the full run again. Escape cancels an armed zoom. Board undo covers chart settings. Logs remain read-only.

### Rendering decision

Local D3 charts share the board’s coordinates, gestures, history and two-second idle polling. An exported image would need regenerating after each write and would lose sample inspection. [TensorBoard](https://www.tensorflow.org/tensorboard/get_started) can serve a full dashboard from a log directory, which would require managing another process and routing access to it through remote previews. [W&B report embeds](https://docs.coreweave.com/products/wandb/reports/embed-reports) require a public project or a shared report link. Neither service is required for this workflow. Training data stays local unless the user explicitly shares their viewer.

The dependency-free reader checks TFRecord and W&B record checksums, decodes scalar summaries and W&B history (binary versions 0 and 1 or JSONL), and leaves incomplete trailing records for a later poll. A process-local cache retains up to four readers. Each tracks its last complete offset and bounded series. Replacement, shrinkage or changes in the prior file’s leading or trailing bytes trigger a fresh scan. This assumes append-only training logs. In-place rewrites in the middle of a growing file can be missed. Initial scans of large files can take time, and browser previews transfer bounded series on each change. No point data enters board state or undo history.

Long histories use bucket extrema and endpoints, so smoothing and zoom operate on preview points. Hover the run name for the file path and any reader warnings. See [limits and commands](../chalkboard/AGENTS.md#training-metrics). This prototype leaves cross-file overlays, automatic log rotation to a new path, cloud queries, histograms and media to other tools. SVG snapshots label the file and selected tags. The [humanoid replay](../tests/README.md#replay-training-logs) works without either SDK.
