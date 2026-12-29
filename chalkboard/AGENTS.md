# Using Chalkboard as an agent

Chalkboard is a spatial workspace for a directory. A directory can have multiple named boards, each containing positioned nodes that display files, folders, board-owned text, and shapes. The browser viewer and agent commands operate on the same boards.

Use the installed CLI through a shell tool or the authenticated HTTP API below. Make board edits through these interfaces. Direct edits to exported metadata or state files bypass board history and validation.

From the workspace root, explicitly load `.chalkboard/AGENTS.md` or reference it in your workspace instructions. Client discovery varies. `chalkboard init` refreshes this guide and its entry files inside `.chalkboard/` (`CLAUDE.md`, `GEMINI.md`, and `.github/copilot-instructions.md`).

## Discover and create boards

Replace `/path/to/workspace` with the directory containing `.chalkboard/`, even when starting inside that folder. For a new workspace, run `chalkboard -C /path/to/workspace init --json` first. Initialization creates no default board. Use `--board NAME` for board-specific commands except `new` and `view`, which take a positional name.

```sh
chalkboard -C /path/to/workspace ls --json
chalkboard -C /path/to/workspace new research --no-open --json
chalkboard -C /path/to/workspace describe --board research "Results and review notes" --json
chalkboard -C /path/to/workspace snapshot --board research --json
```

`ls` returns board IDs, names, descriptions, timestamps, and revisions. Names are case-sensitive and match `[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}`. `new --no-open` creates a board without launching a viewer. `describe` without text reads the description (up to 10,000 characters).

`snapshot` returns the committed board with its `revision`, coordinate conventions, and `nodes` ordered back to front. Each `source` includes `path`, `exists`, `kind`, `size`, and `version`. Selection, focus, and camera are local to each viewer. `nodes list --board NAME --json` returns just the stored nodes without live source checks.

## Nodes, sources, and coordinates

A file node references an existing file or directory on the server. Relative paths resolve against the workspace. Explicit absolute paths can reference external sources. Chalkboard stores resolved paths, so moved files need a new reference. Several nodes can share a source. Removing a node preserves the file and other instances.

`x` and `y` mark the top-left corner in world units (24 CSS pixels at zoom 1). X increases rightward and Y downward. Pan and zoom leave geometry unchanged. For expanded images and videos, update one dimension to scale proportionally or supply both at the current aspect ratio. Other nodes resize their windows independently.

Check `collapsed` and `expandable` before expanding a source. Folders and unsupported files start collapsed. Images, MP4/M4V/MOV/WebM videos, supported text/code/CSV files, Word and Excel have previews. Missing sources retain their nodes.

## Make board edits

These are shell-tool calls. Replace `NODE_ID` with an ID returned by Chalkboard.

```sh
chalkboard -C /path/to/workspace nodes add --board research --text "Next steps" --x 0 --y 0 --json
chalkboard -C /path/to/workspace nodes add --board research --file reports/results.csv --x 12 --y 0 --json
chalkboard -C /path/to/workspace nodes add --board research --shape rectangle --label "Review" --x 0 --y 6 --json
chalkboard -C /path/to/workspace nodes move --board research --id NODE_ID --x 4 --y 3 --json
chalkboard -C /path/to/workspace nodes resize --board research --id NODE_ID --width 12 --height 8 --json
chalkboard -C /path/to/workspace nodes update --board research --id NODE_ID --changes '{"text":"Ready for review","font_color":"#171717","fill":"#ffffff"}' --json
chalkboard -C /path/to/workspace nodes reorder --board research --id NODE_ID --direction front --json
chalkboard -C /path/to/workspace nodes remove --board research --id NODE_ID --json
```

`nodes add` takes one of `--file PATH`, `--text TEXT`, or `--shape SHAPE [--label TEXT]`. Optional flags include `--x`, `--y`, `--width`, `--height`, `--font-size`, and `--color`. Add, move, resize, and update return `{node, revision}`. Read `node.id` for later edits.

`nodes remove`, `collapse`, `expand`, `group`, `ungroup`, and `reorder` take `--id ID [ID ...]` and return the full board. Reorder also requires `--direction up|down|front|back`.

## Shared JSON command API

`chalkboard -C /path/to/workspace command --board NAME --json PAYLOAD` accepts a JSON object. Use `@filename` to load JSON from a file or `-` to read standard input. Successful commands return the resulting board. The same command objects work over HTTP.

| Operation | Command object |
| --- | --- |
| Create a node | `{"op":"add","node":{"type":"text","text":"Note","x":0,"y":0}}` |
| Reference a source | `{"op":"add","node":{"file":"report.md","x":12,"y":0}}` |
| Update one node | `{"op":"update","id":"NODE_ID","changes":{"x":2,"y":4}}` |
| Transform several nodes | `{"op":"transform","nodes":[{"id":"NODE_ID","x":2,"y":4,"width":10,"height":8}]}` |
| Remove nodes | `{"op":"remove","ids":["NODE_ID"]}` |
| Collapse or expand | `{"op":"collapse","ids":["NODE_ID"]}` or `{"op":"expand","ids":["NODE_ID"]}` |
| Group or ungroup | `{"op":"group","ids":["ID_A","ID_B"]}` or `{"op":"ungroup","ids":["ID_A"]}` |
| Change stacking | `{"op":"reorder","ids":["NODE_ID"],"direction":"front"}` |
| Describe a board | `{"op":"describe","description":"Results and notes"}` |
| Undo or redo | `{"op":"undo"}` or `{"op":"redo"}` |
| Atomic batch | `{"op":"batch","commands":[COMMAND,COMMAND]}` |

Replace `COMMAND` with 1–500 ordered commands. A batch commits as one undo step or fails in full. Nested batches and history commands are rejected. This example adds a shape and updates the board description together.

```sh
chalkboard -C /path/to/workspace command --board research --json \
  '{"op":"batch","commands":[{"op":"add","node":{"type":"shape","shape":"ellipse","text":"Review","x":3,"y":8}},{"op":"describe","description":"Ready for review"}]}'
```

Use distinct IDs in each selection. Removing nodes clears any resulting singleton group. Geometry targets only listed nodes. Grouping requires two or more nodes and merges their existing groups. Groups are flat and share a `group_id`. Ungrouping one member dissolves its group. Reordering preserves relative order within the selection. `up` and `down` move one layer.

Collapse creates a 10 × 2 source card. Expand restores saved dimensions around its current center. Shrinking an expanded source below one unit on either axis triggers collapse, except when reframing a crop.

Node creation accepts `id`, `type`, `file` (or `source: {"path":"..."}`), and the update fields below. Board-owned types are `text` and `shape`. Shapes accept `rectangle`, `ellipse`, or `diamond`. Source nodes require a path. IDs and source references are immutable. Omit `id` to generate one or supply `node_` followed by 32 lowercase hex digits, unique within the board. An explicit ID lets later commands in the same batch target the new node.

| Update fields | Values and meaning |
| --- | --- |
| `x`, `y` | Finite numbers between −1,000,000 and 1,000,000 |
| `width`, `height` | Finite numbers from 0.01 to 100,000, subject to media proportions |
| `text` | Text or shape label, up to 100,000 characters |
| `shape` | `rectangle`, `ellipse`, `diamond` on shape nodes |
| `font_size`, `font_family` | 1–10,000 CSS pixels and a family name up to 200 characters |
| `font_color`, `border_color`, `fill` | Use `#RGB`, `#RRGGBB`, or `#RRGGBBAA`. Border and fill also accept `transparent` |
| `color` | Shorthand for font and border colors when their separate fields are omitted |
| `stroke_width` | Number from 0 to 20 |
| `horizontal_align` | `left`, `center`, `right` on text or shape nodes |
| `vertical_align` | `top`, `middle`, `bottom` on text or shape nodes |
| `crop` | Image-only object with normalized `x`, `y`, `width`, `height`, entirely inside the image |

Crop origins range from 0 to 1, and crop dimensions from 0.001 to 1. Use `{"x":0,"y":0,"width":1,"height":1}` to reset the crop. Cropping preserves source bytes. A crop change may include both node dimensions to reframe the cropped region. Boards support up to 10,000 nodes.

## Graph nodes

For example, link an existing workspace CSV with a header row:

```json
{"op":"add","node":{"type":"graph","x":0,"y":0,"width":18,"height":12,"graph":{"kind":"scatter","file":"harvest.csv","x":"height","y":"yield","color":"variety","title":"Harvest"}}}
```

Node x and y are board coordinates. Graph x and y are column names. The result
includes the new node ID. Use `nodes list` to inspect recipes. Replace the whole
recipe with `{"op":"update","id":"NODE_ID","changes":{"graph":RECIPE}}`.
Use `batch` for multiple views and `expected_revision` for concurrent edits.

Example recipes for manually entered data, another linked view, and a function:

```json
{"kind":"line","rows":[{"day":1,"n":7},{"day":2,"n":12}],"x":"day","y":"n"}
```
```json
{"kind":"histogram","file":"harvest.csv","x":"yield","bins":15,"color":"variety"}
```
```json
{"kind":"function","expression":"sin(2*x)*exp(-x/5)","min":0,"max":12}
```

- Use exactly one of `rows` (board-owned records with string, number or null values)
  or `file` (workspace-relative UTF-8 CSV up to 1 MiB). Use 1–10,000 records,
  unique headers, and numeric values for Y and histogram X. Referenced files
  stay on disk. File changes refresh in the viewer. Inline rows belong to one node.
- Scatter, line and box use X and Y. Lines connect observations in ascending
  numeric X order or input order for labels. Box plots group by X.
  Optional `color` splits series by category. Histograms stack counts and
  accept 1–200 bins (default 15). All recipes accept a title.
- Functions sample 801 points over an increasing domain (default −10 to 10).
  Use x, pi, e, parentheses, + - * / ^ and unary sin, cos, tan, sqrt, abs,
  log (natural) or exp. Write multiplication explicitly. The browser checks
  expressions and CSV column mappings at render time. Check the rendered plot
  for missing columns, invalid expressions or discontinuities.

## Concurrency, errors, and history

With `--json`, success returns `{"ok":true,"data":RESULT}`. Command failures return `{"ok":false,"error":{"code":"CODE","message":"..."}}` and exit 1. Syntax errors go to stderr and exit 2. Use subcommand `--help` for syntax.

For shared edits, read the snapshot’s `revision` and pass it to `command --expected-revision REVISION`. On `STALE_REVISION`, reload and reconcile before retrying. After an uncertain result, check the board first. Adding an existing ID fails with `NODE_EXISTS`.

Use `undo --board NAME --json` or `redo --board NAME --json` for shared history (up to 100 steps across sessions, including human edits). Effective changes increment the revision, including undo and redo. Fresh edits clear redo. Source writes are outside board history and batches.

## Snapshots and a viewer for the user

```sh
chalkboard -C /path/to/workspace snapshot --board research --output /tmp/research.json --json
chalkboard -C /path/to/workspace snapshot --board research --output /tmp/research.svg --json
chalkboard -C /path/to/workspace view research --background --no-browser --json
chalkboard -C /path/to/workspace preview status --board research --json
chalkboard -C /path/to/workspace preview stop --board research --json
```

Use a new `.json` or `.svg` path outside `.chalkboard/`. Existing files, symlinks, and referenced sources are protected. Export returns `{output, revision}`. SVG fits all nodes and may embed source images. It omits live editors and text previews, approximates label wrapping, and fails with `UNSUPPORTED_SNAPSHOT` for cropped images. Use JSON for exact state.

For JSON viewer output, use `--background`. Repeat the same command to reuse a running preview. Check `running` and share the complete `local_url` or, for remote access, `public_url`. Add `--tunnel` to `view` for a temporary Cloudflare link (`cloudflared` required). Stop the existing preview before switching modes. Restarting generates a fresh login link. Anyone with the link can browse workspace files, edit boards, and save eligible Markdown files. Share it only with the intended user.

## HTTP clients

Start a viewer as above and use its reported server address and session token. The token is supplied in the login URL’s `token` query parameter. Send `Authorization: Bearer TOKEN` or authenticate through that login URL and retain the session cookie. URL-encode query values. Browser mutations must use the viewer’s own origin. All endpoints below require authentication. JSON successes are direct results, and errors use `{"error":{"code":"CODE","message":"..."}}` with an HTTP error status.

| Method and path | Result or request |
| --- | --- |
| `GET /api/boards` | List board metadata |
| `GET /api/board?board=NAME` | Full board and source availability |
| `POST /api/command?board=NAME` | Shared command object as JSON, returning the full board |
| `GET /api/files?path=PATH` | Workspace directory entries and breadcrumbs; omitted path selects the workspace root |
| `GET /api/source-info?board=NAME&id=NODE_ID` | Source metadata and preview availability |
| `GET /api/source?board=NAME&id=NODE_ID` | Source preview by committed node ID, including video byte ranges |
| `GET /api/file-preview?path=PATH` | Read-only preview before adding a node |
| `POST /api/markdown?board=NAME&id=NODE_ID` | Save Markdown source using the versioned request below |

Send `Content-Type: application/json` on JSON POST requests, with a body of at most 2 MiB. For command concurrency, include `expected_revision` as a top-level field alongside `op`. HTTP board queries default to the viewer’s board when omitted. Select a board explicitly when a client works across boards. Use the CLI for initialization and board creation.

Set `CHALKBOARD_URL` to the viewer origin and `CHALKBOARD_TOKEN` to the login token.

```sh
curl --fail-with-body "$CHALKBOARD_URL/api/command?board=research" \
  -H "Authorization: Bearer $CHALKBOARD_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"op":"add","node":{"type":"text","text":"Review complete","x":0,"y":0}}'
```

## Source previews and Markdown saves

`/api/files` and `/api/file-preview` resolve paths within the workspace, including symlink targets. Path previews exclude `.chalkboard`, `.git`, and `__pycache__`. For an image relative to a Markdown file, append `&board=NAME&relative_to=NODE_ID` to the file-preview query.

Text previews return the first 1 MiB as UTF-8. PNG, JPEG, GIF, WebP, BMP and Office previews accept files up to 32 MiB per file. Office XML parts are limited to 4 MiB each. Word (`.docx`) returns JSON blocks. Excel (`.xlsx`) returns sheet names and cells for one visible worksheet. Append `&sheet=0` for the first sheet or use another zero-based index. Check `truncated` for partial Office results. Excel shows up to 200 rows and 40 columns, using saved results or formula text. Office previews are read-only.

To replace a workspace `.md` source, read `/api/source` and keep its `X-Markdown-Version` header. POST `{"text":"Replacement Markdown","version":"VERSION_FROM_HEADER"}` to `/api/markdown` with the same board and node ID and an `Origin` header matching the viewer origin. Retain the returned `version` for the next save. On `SOURCE_CHANGED` (409), preserve your draft, reload, and reconcile before retrying.

Both versions must fit in 1 MiB of UTF-8 with uniform LF or CRLF endings. Saves preserve the original BOM and line endings. Read-only files and hard links are rejected.
