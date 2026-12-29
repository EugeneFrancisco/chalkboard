# Using Chalkboard as an agent

Chalkboard is a spatial workspace for a directory. A directory can have multiple named boards, each containing positioned nodes that display files, folders, board-owned text, and shapes. The browser viewer and agent commands operate on the same boards.

Use the installed `chalkboard` CLI through your shell tool to inspect and edit boards. A client with HTTP tools can use the authenticated endpoints below. Run commands against the working directory containing this `.chalkboard/` folder. Board edits must go through these interfaces. Directly changing checkpoints, databases, or exported state files bypasses the supported interface.

Load this guide into your agent context before using Chalkboard. Entry files are available at `.chalkboard/CLAUDE.md`, `.chalkboard/GEMINI.md`, and `.chalkboard/.github/copilot-instructions.md`; each references this guide. When starting an agent in the workspace directory, explicitly ask it to read `.chalkboard/AGENTS.md` or include that path in the workspace’s existing agent instructions. Automatic discovery inside `.chalkboard/` depends on the client. Use `-C` with the workspace directory even if your agent starts inside `.chalkboard/`.

## Discover and create boards

Use `-C /path/to/workspace` to select a directory explicitly. In these examples, replace `/path/to/workspace` with that directory. Each board-specific command requires `--board NAME`, except `new` and `view`, which take the name as a positional argument.

```sh
chalkboard -C /path/to/workspace ls --json
chalkboard -C /path/to/workspace new research --no-open --json
chalkboard -C /path/to/workspace describe --board research "Results and review notes" --json
chalkboard -C /path/to/workspace snapshot --board research --json
```

`ls` returns boards with IDs, names, descriptions, timestamps, and revisions. Board names are case-sensitive, 1–80 characters, start with a letter or digit, and allow spaces, dots, underscores, and hyphens. `new --no-open` creates a board without starting a viewer. Reuse an existing board when appropriate. `describe` without description text reads its description. `snapshot` without an output path returns the full board, including `revision`, ordered `nodes`, and source availability information. `nodes list --board NAME --json` returns just the node array.

For a directory that has not been initialized, run `chalkboard -C /path/to/workspace init --json` first. Re-running initialization refreshes this guide from the installed application.

## Nodes, sources, and coordinates

A file node references a source on the host running Chalkboard. Relative paths resolve against the workspace directory. Multiple nodes can reference the same source. Removing a node removes its board instance and preserves its source file. Text and shape labels belong to the board. Change source-file contents through the source file or a supported source editor. A node update with `text` edits board-owned text or a shape label.

Positions `x` and `y` locate the top-left corner in world lattice units. One unit equals 24 CSS pixels at zoom 1. Positive x points right and positive y points down. Pan and zoom leave these coordinates unchanged. Width and height are positive lattice dimensions. Image and video resizing preserves proportions. Other nodes use window resizing. Cropping changes an image node’s visible region and preserves source bytes.

Read IDs from command results or snapshots. Shared `add` commands can supply a stable ID matching `node_` followed by 32 lowercase hexadecimal characters, unique within that board. Otherwise Chalkboard generates the ID. Snapshots order nodes from back to front. Nodes in the same group share `group_id`. Grouping is flat, and geometry commands target the explicitly supplied node IDs.

File types are inferred from paths. Images and videos have media previews, text/code/CSV files have previews, folders support browsing, and `.docx` and `.xlsx` have read-only views. Other files appear as collapsed reference cards. Check `collapsed`, `expandable`, and source availability in the returned state before requesting unsupported actions. Missing sources retain their nodes. Moved sources currently require a new reference.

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

`nodes add`, `move`, `resize`, and `update` return `{node, revision}`. `nodes remove`, `collapse`, `expand`, `group`, and `ungroup` accept `--id ID [ID ...]` and return the resulting board. `reorder` also takes `--direction up|down|front|back`, preserving the selected nodes’ relative order. Group requires at least two nodes and includes all members of any selected existing group. Ungroup clears the selected groups. Collapse applies to expanded source nodes. Expand restores saved dimensions around the node center when supported. Shrinking an expanded source viewport below one unit on either axis can collapse it automatically.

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

The batch row shows structure. Replace `COMMAND` with command objects. A batch accepts 1–500 ordered commands, commits atomically, and creates one undo step. Nested batches and undo/redo inside batches are rejected. Explicit IDs let later commands refer to nodes added earlier in the batch.

Node creation accepts `id`, `type`, `file` (or `source: {"path":"..."}`), and the update fields below. Board-owned types are `text` and `shape`. Shapes accept `rectangle`, `ellipse`, or `diamond`. Source nodes require a path. Node IDs and sources are fixed after creation.

| Update fields | Values and meaning |
| --- | --- |
| `x`, `y` | Finite numbers between −1,000,000 and 1,000,000 |
| `width`, `height` | Finite numbers from 0.01 to 100,000, subject to media proportions |
| `text` | Text or shape label, up to 100,000 characters |
| `shape` | `rectangle`, `ellipse`, `diamond` on shape nodes |
| `font_size`, `font_family` | Font size from 1 to 10,000 CSS pixels and a font family string |
| `font_color`, `border_color`, `fill` | Hex colors with 3, 6, or 8 digits after `#`; border and fill also accept `transparent` |
| `color` | Shorthand for font and border colors when their separate fields are omitted |
| `stroke_width` | Number from 0 to 20 |
| `horizontal_align` | `left`, `center`, `right` on text or shape nodes |
| `vertical_align` | `top`, `middle`, `bottom` on text or shape nodes |
| `crop` | Image-only object with normalized `x`, `y`, `width`, `height`, entirely inside the image |

Crop origins range from 0 to 1, and crop dimensions from 0.001 to 1. Use `{"x":0,"y":0,"width":1,"height":1}` to reset the crop. A crop change may include both node dimensions to reframe the cropped region. Boards support up to 10,000 nodes.

## Concurrency, errors, and history

Use `--json` for tool calls. CLI success is `{"ok":true,"data":RESULT}`. Failures return `{"ok":false,"error":{"code":"CODE","message":"..."}}` with exit status 1. Argument parsing errors use stderr and exit status 2. Consult `chalkboard --help` or a subcommand’s `--help` for argument syntax.

Read a snapshot’s revision before changing a board shared with a human or another agent. Supply it as `command --expected-revision REVISION`. `STALE_REVISION` means the board changed. Reload, reconcile the intended edit, and retry with the current revision. Repeating an `add` with the same explicit ID returns `NODE_EXISTS`. Inspect the current state after an uncertain tool result before retrying a mutation.

Other useful errors include `NOT_INITIALIZED`, `BOARD_REQUIRED`, `BOARD_NOT_FOUND`, `NODE_NOT_FOUND`, `SOURCE_NOT_FOUND`, `INVALID_COMMAND`, `INVALID_NODE`, `INVALID_GEOMETRY`, and `UNSUPPORTED_ACTION`. Use the code and message to correct the request.

`undo --board NAME --json` and `redo --board NAME --json` operate on shared board history, including human edits. Effective changes increase the board revision. New changes clear redo. Source-file edits have separate integrity checks and are outside board undo and atomic board batches.

## Snapshots and a viewer for the user

```sh
chalkboard -C /path/to/workspace snapshot --board research --output /tmp/research.json --json
chalkboard -C /path/to/workspace snapshot --board research --output /tmp/research.svg --json
chalkboard -C /path/to/workspace view research --background --no-browser --json
chalkboard -C /path/to/workspace preview status --board research --json
chalkboard -C /path/to/workspace preview stop --board research --json
```

JSON snapshots provide structural state. SVG snapshots provide a standalone visual overview with available previews. Choose a new output file outside `.chalkboard/`; existing files and referenced sources are protected from overwrite. Opening a viewer gives the user a login URL. On a remote host, add `--tunnel` to `view` for an authenticated public preview when `cloudflared` is installed. Retrieve the current URL with `preview status`. Login URLs contain credentials and should be shared only with the intended user. The viewer refreshes committed changes while idle.

## HTTP clients

Start a viewer as above and use its reported server address and session token. The token is supplied in the login URL’s `token` query parameter. Send `Authorization: Bearer TOKEN` or authenticate through that login URL and retain the session cookie. URL-encode query values. Browser mutations must use the viewer’s own origin. All endpoints below require authentication. JSON successes are direct results, and errors use `{"error":{"code":"CODE","message":"..."}}` with an HTTP error status.

| Method and path | Result or request |
| --- | --- |
| `GET /api/boards` | List board metadata |
| `GET /api/board?board=NAME` | Full board and source availability |
| `POST /api/command?board=NAME` | Shared command object as JSON, returning the full board |
| `GET /api/files?path=PATH` | Workspace directory entries and breadcrumbs; omitted path selects the workspace root |
| `GET /api/source-info?board=NAME&id=NODE_ID` | Source metadata and preview availability |
| `GET /api/source?board=NAME&id=NODE_ID` | Node source preview; video supports byte-range requests |
| `GET /api/file-preview?path=PATH` | Read-only workspace preview before adding a node |
| `POST /api/markdown?board=NAME&id=NODE_ID` | Save Markdown source using the versioned request below |

Send `Content-Type: application/json` on JSON POST requests, with a body of at most 2 MB. For command concurrency, include `expected_revision` as a top-level field alongside `op`. HTTP board queries default to the viewer’s board when omitted. Select a board explicitly when a client works across boards. Use the CLI for initialization and board creation.

A command tool can make an authenticated HTTP edit with the following request, using its session address and token.

```sh
curl --fail-with-body "$CHALKBOARD_URL/api/command?board=research" \
  -H "Authorization: Bearer $CHALKBOARD_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"op":"add","node":{"type":"text","text":"Review complete","x":0,"y":0}}'
```

Markdown editing requires a referenced workspace `.md` file. Read its source preview and retain the `X-Markdown-Version` response header. POST `{"text":"Replacement Markdown","version":"VERSION_FROM_HEADER"}` to `/api/markdown`, including an `Origin` header equal to the viewer origin. The result contains the new `version`. This writes the source file. It supports writable UTF-8 documents up to 1 MiB with uniform LF or CRLF endings. `SOURCE_CHANGED` signals a version or file-location conflict. Preserve the draft and reload before reconciling and retrying. Word and Excel editing are currently unavailable.
