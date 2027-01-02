# Working with Chalkboard

Chalkboard gives a project directory an infinite whiteboard. You can put a table beside a plot of the same data, add a note about an outlier, and leave the comparison laid out for someone to open later. The files stay where they are. One directory can hold several named boards, each with its own layout and description.

The browser and your commands edit the same board. Use the CLI from a shell tool, or the [HTTP API](#http-clients) when a viewer is running. Use these interfaces for all board edits so validation and undo work. Leave the files inside `.chalkboard/` to Chalkboard.

[Build a comparison](#build-a-comparison) · [Inspect a board](#inspect-a-board) · [Edit nodes](#edit-individual-nodes) · [Batch edits](#json-commands-and-batches) · [Training metrics](#training-metrics) · [Open a viewer](#open-a-viewer-for-the-user)

## What lives where

- A **workspace** is the directory containing `.chalkboard/`. A **board** shows only what you choose to add.
- A **node** is one item on a board. Each node has its own ID, position and size. Two nodes can show the same source file in different places. Move, crop or remove one and the file and the other node stay intact.
- **Board content** includes notes, shapes, arrows and graph settings. A graph can store its own rows or read a CSV or NumPy file from the workspace.
- **Source edits** change the file on disk. Saving an eligible Markdown file is a separate, version-checked operation. Board undo cannot reverse it. Word, Excel and PowerPoint previews are read-only.

## Find a board or create one

Use the requested workspace. If its location is unclear, look for the nearest `.chalkboard/` directory in the current directory or its parents up to the project root. If needed, search within this project, including hidden and Git-ignored directories. Ask which workspace to use if several match. If none exists, tell the user how to initialize the intended directory unless they have already requested initialization.

Run the examples from the workspace root. From elsewhere, put `-C /path/to/workspace` immediately after `chalkboard`. Point it at the parent of `.chalkboard/`.

For a new workspace, run `chalkboard init --json` once. It creates `.chalkboard/` with no default board and returns `root`, `directory`, and `schema_version`. Repeating it preserves existing boards. In initialized workspaces, `init`, `view`, and `new` create `.chalkboard/.gitignore` with a single `*` rule if missing. Existing ignore files and Git tracking stay unchanged.

Before moving a version 1 workspace, stop old viewers and run `chalkboard init --json` in its original location. This saves a database backup and upgrades all boards and history to version 2. `view` and `new` also perform this upgrade. If a board edit returns `SCHEMA_VERSION` for version 1, run `init` first. Older clients cannot open an upgraded workspace.

List the boards with this command.

```sh
chalkboard ls --json
```

Check names, descriptions, IDs, timestamps and revisions before creating anything. If the board already exists, go straight to [inspecting it](#inspect-a-board). To create a board called `research` without launching a viewer, run

```sh
chalkboard new research --no-open --json
chalkboard describe --board research "Compare harvest yield by plant height" --json
```

Names are case-sensitive and must match `[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}`. Quote names containing spaces. Use a positional name for `new` and `view`, and `--board NAME` for other board commands. Omit the description to read it. Descriptions can contain up to 10,000 characters.

## Build a comparison

Suppose the workspace contains `harvest.csv` with columns `height,yield,variety`. Put the table on the left, a scatter plot on the right and a question underneath. Both views read the same file.

```sh
chalkboard nodes add --board research --file harvest.csv --x -19 --y -7 --width 18 --height 12 --json
chalkboard command --board research --json - <<'JSON'
{
  "op": "add",
  "node": {
    "type": "graph", "x": 1, "y": -7, "width": 18, "height": 12,
    "graph": {
      "kind": "scatter", "file": "harvest.csv", "title": "Harvest",
      "x": "height", "y": "yield", "color": "variety"
    }
  }
}
JSON
chalkboard nodes add --board research --text "Does yield rise with height for every variety?" --x -19 --y 6 --width 38 --json
chalkboard snapshot --board research --json
```

The outer `x` and `y` place the graph on the board. Inside `graph`, they name CSV columns. The two views are each 18 units wide with a 2-unit gap. To see the result locally, run `chalkboard view research`.

## Inspect a board

After moving a file or folder within the workspace, run the snapshot command below. Chalkboard looks up moved references automatically, including files inside moved folders and linked CSV and NumPy graphs. Inspect the current `source.path` or workspace-relative `graph.file`. Source and node IDs, layout, revision and undo history survive a move, even when an older node used the destination path. If no move is found, a replacement at the same path is accepted. A missing source keeps its last path and reports `exists: false`.

For an existing workspace, run `chalkboard init --json` or open a viewer after updating and before moving files. On macOS this also records file bookmarks for Finder moves. Automatic recovery requires an observed filesystem identity. It cannot track a move outside the workspace, across volumes, or through a replacement symlink.

```sh
chalkboard snapshot --board research --json
chalkboard nodes list --board research --json
```

With `--json`, successful CLI calls return `{"ok":true,"data":RESULT}`. Read the following fields inside `data` for a snapshot.

| Field | How to use it |
| --- | --- |
| `revision` | Check that the board is still current before writing. |
| `nodes` | Read back to front. Use each node’s `id` to target edits and its bounds to find free space. |
| `nodes[].source` | Check a file or folder’s `path`, `exists`, `kind`, `size` and `version`. Use `workspace_path` for the relative path when present. External and excluded paths omit it. Missing files keep their nodes. |
| `nodes[].metrics` | Inspect training chart settings. Use `nodes metrics` for scalar data. |
| `nodes[].numpy` | Saved [array slice](#numpy-nodes). Use `nodes numpy` for the resolved settings, array names, shape and values. |
| `nodes[].graph` | Inspect the plot settings. Linked graphs use `graph.file` and report `csv_version` on the node for both CSV and NumPy files. |
| `coordinates` | Interpret positions and dimensions in world units. |

Use `nodes list` for the node array with resolved paths. Use `snapshot` for live availability and version information. Selection, focus and camera position belong to each viewer.

### Find text in a viewer

In a browser tool with the authenticated viewer open, evaluate the following JavaScript. This uses the same Find panel as Command/Ctrl+F.

```js
(async () => {
  const hits = await Chalkboard.find.search("accuracy", []);
  if (hits.length) await Chalkboard.find.go(0);
  return hits;
})()
```

Pass an array of node IDs as the second argument to limit the search. An empty array searches the whole board. Omit it to use the viewer's selection. A single selected node opens the first match automatically. Results contain `id`, `prefix`, `match`, and `suffix`, plus a workspace-relative `path` when available and a one-based `page` for PDFs and slides or a zero-based `sheet` and one-based `row` and `column` for Excel. Search matches literal text without regard to case, within preview limits. Scanned images require a text layer. Call `Chalkboard.find.go(i)` with a zero-based result index or `Chalkboard.find.close()` to dismiss the panel and restore the file view. Search and navigation affect only this browser tab.

### Place and size nodes

**Center new layouts around `(0, 0)`, the center of the screen when the board first opens.** Use consistent gaps and spread nodes on both sides of the origin. On an existing board, follow the surrounding layout unless the user asks you to rearrange it.

A node’s `(x, y)` is its **top-left corner**. X increases to the right and Y increases downward. One unit is 24 CSS pixels at zoom 1. Panning and zooming leave the coordinates unchanged.

- Include all node widths, heights and gaps when measuring the layout. For a layout `W` units wide and `H` units tall, start its top-left corner at `(-W/2, -H/2)`.
- For example, place two 10 × 8 nodes at `(-11, -4)` and `(1, -4)`. This centers the pair with a 2-unit gap.
- To place a neighbor to the right, use `x + width + gap` and keep the same `y`.
- For expanded images and videos, use `nodes update` with just `width` or `height` to scale proportionally. If you supply both, preserve the current aspect ratio. Other nodes resize their windows independently.
- Check `collapsed` and `expandable` before expanding a source. Folders and unsupported files start collapsed. Images, MP4/M4V/MOV/WebM videos, supported text, code, CSV, PDF, Word, Excel, PowerPoint, [NumPy arrays](#numpy-nodes) and [training logs](#training-metrics) have previews.

Collapse creates a 10 × 2 source card. Expand restores saved dimensions around its current center. Shrinking an expanded source below one unit on either axis triggers collapse, except when reframing a crop.

After a program update, check the current snapshot even if the board revision is unchanged. A previously unsupported card can gain `expandable: true` while remaining collapsed. Use its existing ID to expand it.

```sh
chalkboard snapshot --board research --json
chalkboard nodes expand --board research --id NODE_ID --json
```

## Edit individual nodes

Use `nodes add` with one of `--file PATH`, `--text TEXT` or `--shape SHAPE [--label TEXT]`. Optional flags include `--x`, `--y`, `--width`, `--height`, `--font-size` and `--color`.

A file node references an existing file or directory on the server. Relative paths resolve against the workspace. Chalkboard resolves symlinks when adding a source. Targets inside the workspace follow it when the entire directory moves, even if added by absolute path. External targets keep absolute paths. Returned `source.path` is always absolute. A replacement symlink at the saved target appears missing. Use JSON commands for [arrows](#arrow-nodes) and [graphs](#graph-nodes).

When adding an image, omit both dimensions to fit its displayed aspect ratio inside 10 × 8 units. Extreme panoramas keep a minimum short side of one unit. Supply just one dimension to set the scale. Rotation and an initial crop count toward the ratio. Supplying both dimensions creates an explicit frame that may have margins. If the server cannot read image dimensions or lacks Pillow, it uses the default frame for missing dimensions.

For example, if the workspace contains `photo.HEIC`, add it at a height of 12 units and inspect its calculated width.

```sh
chalkboard nodes add --board research --file photo.HEIC --height 12 --json
```

To browse a nested folder, pass a directory entry’s `path` back to [`GET /api/files`](#http-clients). Browsing leaves the board unchanged. To place a folder on the board, use its path with `--file`. For example, this adds the current workspace directory as a folder card.

```sh
chalkboard nodes add --board research --file . --x -5 --y -1 --json
```

Add a shape, then substitute its returned `data.node.id` for `NODE_ID` in the edits you want to make.

```sh
chalkboard nodes add --board research --shape rectangle --label "Review" --x -19 --y 10 --json
chalkboard nodes move --board research --id NODE_ID --x 1 --y 10 --json
chalkboard nodes resize --board research --id NODE_ID --width 12 --height 8 --json
chalkboard nodes update --board research --id NODE_ID --changes '{"text":"Ready for review","font_family":"Excalifont","font_color":"#171717","fill":"#ffffff","bold":true,"italic":true,"rounded":true,"border_style":"dashed"}' --json
chalkboard nodes reorder --board research --id NODE_ID --direction front --json
chalkboard nodes remove --board research --id NODE_ID --json
```

Add, move, resize and update return `data.node` and `data.revision`. For `--changes`, supply only the [fields](#node-fields) you want to change.

`nodes remove`, `collapse`, `expand`, `group`, `ungroup`, and `reorder` take `--id ID [ID ...]` and return the full board. Reorder also requires `--direction up|down|front|back`.

## Edit a shared board safely

1. Read `data.revision` from a fresh snapshot.
2. Use `command --expected-revision REVISION` for an edit that depends on that state. For HTTP, put `expected_revision` alongside `op` in the JSON body.
3. On `STALE_REVISION`, reload and reconcile before retrying. If a response was lost, inspect the board before repeating an edit. Reusing a node ID fails with `NODE_EXISTS`.

With `--json`, command failures return `{"ok":false,"error":{"code":"CODE","message":"..."}}` and exit 1. Syntax errors go to stderr and exit 2. Use subcommand `--help` for syntax.

Use `undo --board NAME --json` or `redo --board NAME --json` for shared history (up to 100 steps across sessions, including human edits). Effective changes increment the revision, including undo and redo. Fresh edits clear redo. Source writes are outside board history and batches.

## JSON commands and batches

Use `chalkboard command --board NAME --json PAYLOAD` for graphs, multiple edits or revision checks. Supply a JSON object directly, use `@filename` or pass `-` for standard input. The same objects work over HTTP. A successful command returns the full board. For a single add, the new node is last in `data.nodes` on the CLI.

To add a review marker and change the description in one undo step, run the following with the snapshot’s revision in place of `REVISION`.

```sh
chalkboard command --board research --expected-revision REVISION --json - <<'JSON'
{
  "op": "batch",
  "commands": [
    {"op":"add","node":{"type":"shape","shape":"ellipse","text":"Review","x":1,"y":10}},
    {"op":"describe","description":"Harvest comparison ready for review"}
  ]
}
JSON
```

A batch runs 1–500 commands in order. If any command fails, the whole batch fails. Batches cannot contain other batches, undo or redo.

| Operation | Command object |
| --- | --- |
| Create a node | `{"op":"add","node":{"type":"text","text":"Note","x":0,"y":0}}` |
| Reference a source | `{"op":"add","node":{"file":"report.md","x":12,"y":0}}` |
| Paste a copy centered at a point | `{"op":"paste","nodes":[{"type":"text","text":"Note","width":6,"height":2}],"x":12,"y":0}` |
| Update one node | `{"op":"update","id":"NODE_ID","changes":{"x":2,"y":4}}` |
| Transform several nodes | `{"op":"transform","nodes":[{"id":"NODE_ID","x":2,"y":4,"width":10,"height":8}]}` |
| Remove nodes | `{"op":"remove","ids":["NODE_ID"]}` |
| Collapse or expand | `{"op":"collapse","ids":["NODE_ID"]}` or `{"op":"expand","ids":["NODE_ID"]}` |
| Group or ungroup | `{"op":"group","ids":["ID_A","ID_B"]}` or `{"op":"ungroup","ids":["ID_A"]}` |
| Change stacking | `{"op":"reorder","ids":["NODE_ID"],"direction":"front"}` |
| Describe a board | `{"op":"describe","description":"Results and notes"}` |
| Undo or redo | `{"op":"undo"}` or `{"op":"redo"}` |

Use distinct IDs in each selection. Removing nodes clears any resulting singleton group. Geometry targets only listed nodes. Grouping requires two or more nodes and merges their existing groups. Groups are flat and share a `group_id`. Ungrouping one member dissolves its group. Reordering preserves relative order within the selection. `up` and `down` move one layer.

### Copy and paste nodes

To copy, keep the desired entries from a snapshot's `data.nodes` in back-to-front order. Pass them as the nonempty `nodes` array in `paste`. The required world coordinates `x` and `y` set the center of the combined bounds. The copies appear at the end of the returned board's `nodes` in input order. A single undo removes the whole paste.

This example copies the frontmost two nodes of a nonempty board, or its only node, and centers the copies at `(24, 12)`.

```sh
chalkboard snapshot --board research --json |
  python3 -c 'import json, sys
board = json.load(sys.stdin)["data"]
print(json.dumps({"op":"paste", "nodes":board["nodes"][-2:], "x":24, "y":12}))' |
  chalkboard command --board research --json -
```

Paste generates fresh IDs. Arrows bind to the copies of any included targets. Other tips become free at their translated positions. Optionally supply `ids` with one unused new node ID per entry in order. Duplicate IDs fail with `NODE_EXISTS`. Copied group members form independent groups, and a lone member loses its group. Source nodes keep the same file references, including missing files. Keep the snapshot's `source.id` and `source.path` together or the command fails with `INVALID_SOURCE`. Board-owned text, shapes, arrows and graph settings can be edited independently. The viewer's selection and clipboard stay local to its tab.

### Node fields

Node creation accepts `id`, `type`, `file` (or `source: {"path":"..."}`), and the update fields below. Use `text`, `shape`, `arrow` or `graph` for board content. Shapes accept `rectangle`, `ellipse`, or `diamond`. Source nodes require a path. IDs and source references are immutable. Omit `id` to generate one or supply `node_` followed by 32 lowercase hex digits, unique within the board. An explicit ID lets later commands in the same batch target the new node.

| Update fields | Values and meaning |
| --- | --- |
| `x`, `y` | Finite numbers between −1,000,000 and 1,000,000 |
| `width`, `height` | Finite numbers from 0.01 to 100,000, subject to media proportions |
| `text` | Text or shape label, up to 100,000 characters |
| `auto_size` | Boolean on text nodes only. When true, the viewer resizes the note as you type. False or absent keeps fixed bounds. Other values or node types return `INVALID_NODE`. |
| `shape` | `rectangle`, `ellipse`, `diamond` on shape nodes |
| `font_size`, `font_family` | 1–10,000 CSS pixels and a family name up to 200 characters. Menu values are `Helvetica` (default), `Georgia, serif`, `monospace` and `Excalifont`. The viewer bundles Excalifont and SVG snapshots embed it for handwritten labels. |
| `bold`, `italic`, `underline`, `strikethrough` | Independent booleans for the entire text node or shape label. Missing flags mean `false`. |
| `border_style` | `solid` (default), `dashed` or `dotted` on shapes and text boxes |
| `rounded` | Boolean on rectangles only. Defaults to `false`. Changing to an ellipse or diamond clears this field. |
| `font_color`, `border_color`, `fill` | Use `#RGB`, `#RRGGBB`, or `#RRGGBBAA`. Border and fill also accept `transparent` |
| `fill_style` | Shapes only. `solid` (default), `striped` (diagonal lines with transparent gaps), or `cardstock` (crumpled paper). All use the `fill` color. |
| `color` | Shorthand for font and border colors when their separate fields are omitted |
| `stroke_width` | Number from 0 to 20 px at zoom 1. Invalid values return `INVALID_GEOMETRY`. Text and shape border presets are thin (1), medium (2, default) and thick (4). Width and border color are independent. |
| `horizontal_align` | `left`, `center`, `right` on text or shape nodes |
| `vertical_align` | `top`, `middle`, `bottom` on text or shape nodes |
| `start`, `end`, `heads`, `head`, `snake`, `bends` | [Arrow settings](#arrow-nodes) |
| `metrics` | Complete [training chart settings](#training-metrics) on TensorBoard and W&B nodes |
| `numpy` | Complete [slice settings](#numpy-nodes) on `.npy` and `.npz` nodes |
| `graph` | Complete [graph settings](#graph-nodes) on graph nodes |
| `pdf_view` | PDF-only `page` (default) or `scroll`. Other values return `INVALID_NODE`. |
| `page` | PDF-only integer from 1 to 2147483647, default 1. Invalid values return `INVALID_NODE`. |
| `powerpoint_view` | PowerPoint-only `slide` (default) or `scroll`. Other values return `INVALID_NODE`. |
| `slide` | PowerPoint-only integer from 1 to 2147483647, default 1. Invalid values return `INVALID_NODE`. |
| `crop` | Image-only object with normalized `x`, `y`, `width`, `height`, entirely inside the image |

Text nodes start with transparent fill and border. Fixed boxes wrap and shrink text to fit without changing `font_size`. A canvas click with the text tool sets `auto_size` to true. Dragging out a box or changing its width or height sets it to false. To retain automatic sizing when submitting measured dimensions, include `"auto_size":true` in the same `update`. Commands that only change text do not measure or resize it.

To add a fixed box and a note that will grow when edited in the viewer, run

```sh
chalkboard nodes add --board research --text "Compare the two harvests" --width 8 --height 4 --json
chalkboard command --board research --json '{"op":"add","node":{"type":"text","text":"Notes","auto_size":true,"x":10}}'
```

New rectangles default to a white fill and an ink border. Ellipses and diamonds start transparent. Supply a visible `fill` color to see stripes or cardstock. Invalid formatting flags, border styles, corner settings or fill styles on a shape return `INVALID_NODE`.

Cardstock uses the shape ID as its seed. Moving a shape keeps its folds, resizing recomputes them, and a pasted copy gets a new pattern. The viewer's custom color picker uses the same `fill`, `border_color` and `font_color` fields. To create a shape with custom colors and inspect the resulting fields, run

```sh
chalkboard command --board research --json '{"op":"add","node":{"type":"shape","shape":"rectangle","text":"Review","rounded":true,"fill":"#f4dfb5","fill_style":"cardstock","border_color":"#b16a39","font_color":"#50301a","border_style":"dotted","stroke_width":4,"bold":true,"underline":true}}'
chalkboard snapshot --board research --json
```

To switch the shape to striped Cadmium Yellow in one edit, substitute its ID for `NODE_ID`.

```sh
chalkboard nodes update --board research --id NODE_ID --changes '{"fill":"#fff2bf","fill_style":"striped"}' --json
```

Crop origins range from 0 to 1, and crop dimensions from 0.001 to 1. Use `{"x":0,"y":0,"width":1,"height":1}` to reset the crop. Cropping preserves source bytes. A crop change may include both node dimensions to reframe the cropped region. Boards support up to 10,000 nodes.

## Arrow nodes

Create an arrow with `start` and `end` in world units. Use the same `add` and `update` objects in `chalkboard command` and HTTP `/api/command`. This example draws a straight arrow with a rounded solid head on the left.

```sh
chalkboard command --board research --json '{"op":"add","node":{"type":"arrow","start":{"x":-4,"y":-5},"end":{"x":4,"y":-5},"heads":"start","head":"solid","snake":false}}'
```

The following batch adds a rectangle and connects its right edge to a free tip. Use fresh IDs if repeating the example.

```sh
chalkboard command --board research --json '{
  "op":"batch","commands":[
    {"op":"add","node":{"type":"shape","id":"node_11111111111111111111111111111111","x":-8,"y":-2,"width":6,"height":4}},
    {"op":"add","node":{"type":"arrow","id":"node_22222222222222222222222222222222",
      "start":{"lock":{"id":"node_11111111111111111111111111111111","side":"right","offset":0.5}},
      "end":{"x":6,"y":3},"snake":true,"heads":"both","head":"open"}}
  ]}'
chalkboard nodes update --board research --id node_22222222222222222222222222222222 --changes '{"bends":[6]}' --json
chalkboard snapshot --board research --json
```

- Each endpoint is either a free `{"x":0,"y":0}` or a `lock` as above. Replace the entire endpoint to move, attach or release it. A lock needs the ID of an existing non-arrow node and a `side` of `left`, `right`, `top` or `bottom`. The `offset` runs from 0 to 1 down a vertical edge or right along a horizontal edge. It defaults to 0.5 and is fixed there on ellipses and diamonds. Rounded rectangle locks follow the corner arc. Removing a target releases its tips in place.
- `heads` selects the tipped endpoints. Use `"start"` for the first point, `"end"` for the second (default), or `"both"`. Changing it preserves the endpoint coordinates, locks and bends. The viewer labels the smaller x coordinate as left, breaking ties by smaller y. Compare the resolved endpoints to choose the matching `start` or `end` after they cross. The older `double_headed` boolean still accepts `true` for both and `false` for end only. Read `heads` to distinguish the two single-ended directions. Omit `double_headed` when specifying `heads`.
- `head` selects `"solid"` (default, rounded corners) or `"open"`. Use `snake: true` for rounded right-angle runs. The API defaults to a straight line. Optional `color` and `stroke_width` style the line. Invalid styles or targets return `INVALID_NODE`. Invalid coordinates or offsets return `INVALID_GEOMETRY`.
- Board snapshots expose `arrow_style` with `heads`, `head` and `snake` after arrow creation or a style change. Copy those three fields into an add command to repeat the board's last choice. Undo and redo restore it. Selecting an existing arrow in a viewer can override the next preview locally.
- Inspect the resolved endpoint coordinates and `points`, the ordered [x, y] pairs from start through the corners to end. Bounds are derived. Omit bounds on creation. Subsequent bounds transforms move or scale free tips, while locked tips follow their targets. Arrows accept transform dimensions from 0.01 to 2,000,000. Send bounds changes separately from endpoints and bends.
- For a snake, set `bends` to one signed world-unit offset per interior segment, measured from the start. Use x for a vertical segment and y for a horizontal one, alternating in path order. Above, the vertical segment moves from x = 2 to x = 4. A three-segment snake can take one offset, a five-segment snake can take three. Supply up to 31 offsets. Manual bends can run over attached nodes. The router inserts short turns where needed to keep the tips facing their locked sides. Read `points` for the result. A bend count incompatible with the endpoint axes falls back to automatic routing. Use `[]` to reset. Replacing an endpoint or setting `snake` resets bends unless supplied together.

## Training metrics

Find local logs by filename in the training directory. Add the individual file via `file`. Folder nodes still browse folders. Both log types default to 22 × 14 world units. Each instance has independent `metrics` settings. To compare runs, place their files side by side. To show several scales, add the same file more than once.

| Filename (case insensitive) | Node type and source kind | Scalars |
| --- | --- | --- |
| `events.out.tfevents.*` except `*.profile-empty` | `tensorboard` | Simple values and supported numeric rank-zero tensor summaries |
| `run-*.wandb` or `wandb-history.jsonl` | `wandb` | Numeric history entries. Nested keys join with `/`. Metadata beginning with `_` and media are skipped. |

For example, run this in the humanoid desktop with its `default` board. It places two live reward charts with the same scale settings and prints the first node's ID and available tags.

```sh
board=$(chalkboard command --board default --json - <<'JSON'
{"op":"batch","commands":[
  {"op":"add","node":{"file":"tensorboard/quiet/events.out.tfevents.1797349924.quiet","x":-23,"y":-7,
    "metrics":{"tags":["train/reward","eval/return"],"smoothing":0.6}}},
  {"op":"add","node":{"file":"wandb/offline-run-20261204_223822-s84041/run-s84041.wandb","x":1,"y":-7,
    "metrics":{"tags":["train/reward","eval/return"],"smoothing":0.6}}}
]}
JSON
)
id=$(printf '%s' "$board" | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["nodes"][-2]["id"])')
echo "$id"
chalkboard nodes metrics --board default --id "$id" --json
```

Read raw loss samples and then change the first chart to log-scale loss between steps 500 and 1500.

```sh
chalkboard nodes metrics --board default --id "$id" --tag train/loss --json
chalkboard nodes update --board default --id "$id" --json \
  --changes '{"metrics":{"tags":["train/loss"],"colors":{"train/loss":"#b65e3c"},"smoothing":0.8,"x_axis":"step","x_range":[500,1500],"log_y":true}}'
```

`nodes metrics` works without a viewer, including on collapsed nodes. The result has `kind`, `version`, optional `warning` and `series`. Each entry contains `tag`, raw sample `count` and `latest`. Supply one exact `--tag` to restrict the result to that tag and include `points`. HTTP `GET /api/source` and `GET /api/file-preview` return all available series with `points` instead of `latest`. Points and `latest` are `[step,value,wall_time_seconds_or_null]` in log order. W&B uses the logged step or the zero-based history row and uses `_timestamp` for wall time. Inspect `source.version` for changes. The viewer polls every two seconds while idle. Appends do not advance the board revision. A new log at a different path requires a new node.

Supply a complete `metrics` object in `add` or `update` to replace the presentation in one undo step. Use `{}` to reset. All keys are optional.

| Field | Behavior |
| --- | --- |
| `tags` | Up to eight distinct, nonblank printable names, each up to 256 characters. Omitted or empty shows the first tag. Requested names can arrive later. |
| `colors` | Map up to 128 tag names to `#rrggbb`. Other tags use the chart palette. |
| `smoothing` | 0 (default) through 0.99. Weight given to the previous exponential average, initialized with the first preview point. Raw values remain visible. |
| `x_axis` | `step` (default) or `elapsed` in seconds since the earliest preview timestamp across tags. Samples without a timestamp have no elapsed position. |
| `x_range` | Two increasing finite numbers in the chosen X units. Omit to fit the full history and follow new points. |
| `log_y` | Boolean, default false. Logarithmic display hides nonpositive values. |

Read-only previews accept files up to 256 MiB. They expose up to 128 tags, 4,096 points per tag and 65,536 points total. Long series retain endpoints and bucket minima and maxima. Smoothing uses these preview points before zoom. Check `warning` for sampling, skipped values or incomplete records. An unfinished tail can leave `series` empty until the next append. Binary records over 8 MiB are skipped. JSONL lines over 8 MiB fail the preview.

Invalid settings or node types return `INVALID_METRICS`. Unknown fields or a non-object return `INVALID_COMMAND`. Reads can fail with `NODE_NOT_FOUND`, `NO_SOURCE`, `SOURCE_MISSING`, `UNSUPPORTED_PREVIEW`, `METRICS_UNAVAILABLE` (malformed or over-limit log) or `METRIC_NOT_FOUND` (unavailable CLI tag).

## NumPy nodes

Add a `.npy` file or `.npz` archive with `file`. Each `numpy` node opens at 18 × 12 world units and stores its own read-only view. For an archive named `trial data.npz` containing `samples` of shape `(2, 2, 4)`, these commands inspect the array, preview a different slice, then save that view in one undoable edit.

```sh
added=$(chalkboard nodes add --board research --file 'trial data.npz' --numpy '{"key":"samples"}' --json)
id=$(printf '%s' "$added" | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["node"]["id"])')
chalkboard nodes numpy --board research --id "$id" --json
chalkboard nodes numpy --board research --id "$id" --json \
  --numpy '{"key":"samples","axes":[2,0],"indices":{"1":1}}'
chalkboard nodes update --board research --id "$id" --json \
  --changes '{"numpy":{"key":"samples","axes":[2,0],"indices":{"1":1}}}'
```

Here the displayed table is `samples[:, 1, :].T` with four rows and two columns. The viewer calls these axes D3 and D1. **All API axes and indices are zero-based.** Supply a complete `numpy` object in `add` or `update`. Omitted settings take their defaults. Use `{}` to reset.

| Field | Meaning |
| --- | --- |
| `key` | Exact array name in an archive, defaulting to its first array. Omit for `.npy`. |
| `axes` | Distinct integer axes in row, column order. Defaults to `[0,1]` for rank two and up, `[0]` for a vector and `[]` for a scalar. |
| `indices` | Map each fixed axis number as a string to an integer from zero through that dimension's length minus one. Omitted fixed indices default to zero. Leave out displayed axes. |

`nodes numpy` reads the saved view without a viewer. Override it temporarily with `--numpy` and page with `--row` and `--column` offsets, both starting at zero. The same [HTTP previews](#http-clients) accept `numpy` as URL-encoded JSON and `row` and `column` as integers. Use `/api/source` for a node or `/api/file-preview` for a workspace path. These reads leave the board unchanged.

Results include `shape`, `dtype`, archive `keys`, resolved `numpy`, `total_rows`, `total_columns`, `row`, `column` and `rows`. Each page holds at most 128 × 32 cells as strings. Numbers use up to five significant digits, with scientific notation as needed. For [graph rows](#graph-nodes) before display rounding, use `--plot` or HTTP `plot=1`.

Files and individual uncompressed archive members are limited to 64 MiB each. Archives can contain 1–512 uniquely named arrays with printable names up to 256 characters, stored or deflated. Supported arrays have up to 64 dimensions (32 on NumPy 1.x) and numeric, boolean or fixed-width string elements up to 1,024 bytes each. Object and record arrays are unsupported.

Invalid slice settings return `INVALID_NUMPY`. If a source changed shape or lost a key, inspect it with `--numpy '{}'` before updating. Missing files return `SOURCE_MISSING`. Damaged, unsupported or oversized arrays return `NUMPY_UNAVAILABLE`. Calling `nodes numpy` on another node type returns `UNSUPPORTED_PREVIEW`.

## Graph nodes

Use the [comparison example](#build-a-comparison) to add a graph. To change it, replace the entire `graph` object. For example, turn the scatter plot into a histogram using the graph node’s ID.

```sh
chalkboard nodes update --board research --id NODE_ID --json \
  --changes '{"graph":{"kind":"histogram","file":"harvest.csv","x":"yield","bins":15,"color":"variety"}}'
```

To plot a CSV or NumPy file already on the board, use its `source.workspace_path`
from `chalkboard snapshot --board research --json` as `graph.file`. For a
[NumPy node](#numpy-nodes), also copy `node.numpy` to `graph.numpy`. This matches
dragging the node onto **Add graph** and saving. The file node keeps its position,
size and slice. You can also link a workspace file directly without adding a file
node. For example, add a bar plot of total yield by variety from the comparison file.

```sh
chalkboard command --board research --json - <<'JSON'
{
  "op": "add",
  "node": {
    "type": "graph", "x": 1, "y": 9, "width": 18, "height": 12,
    "graph": {"kind":"bar","file":"harvest.csv","x":"variety","y":"yield","title":"Total yield"}
  }
}
JSON
```

For a vector in `values.npy` and a three-dimensional array named `samples` of shape
`(2, 2, 4)` in `trial data.npz`, add two plots in one undo step. The scatter plot
uses the third dimension for rows, the first for columns and index 1 of the second.

```sh
chalkboard command --board research --json - <<'JSON'
{"op":"batch","commands":[
  {"op":"add","node":{"type":"graph","x":-19,"y":24,
    "graph":{"kind":"line","file":"values.npy","x":"index","y":"c0"}}},
  {"op":"add","node":{"type":"graph","x":1,"y":24,
    "graph":{"kind":"scatter","file":"trial data.npz","x":"c0","y":"c1",
      "numpy":{"key":"samples","axes":[2,0],"indices":{"1":1}}}}}
]}
JSON
```

Each NumPy graph has its own optional `numpy` settings. Omitting them selects
the file's default slice. Refer to the zero-based row number as `index` and the
slice columns as `c0`, `c1`, and so on. Use a nonempty real numeric or boolean
slice of at most 10,000 rows and 64 columns. Invalid graph slices or column names
return `INVALID_GRAPH`. The viewer reads values before display rounding. To inspect
those rows, request `GET /api/file-preview` with `path`, `plot=1` and optional
URL-encoded JSON `numpy`. Check `plot_error` if the returned `rows` are empty.

For a line plot with board-owned data, use this value for `graph`.

```json
{"kind":"line","rows":[{"day":1,"n":7},{"day":2,"n":12}],"x":"day","y":"n"}
```

For a function, supply an expression and an optional domain.

```json
{"kind":"function","expression":"sin(2*x)*exp(-x/5)","min":0,"max":12}
```

- For data plots, use exactly one of `rows` (board-owned records with string, number or null values)
  or `file` (workspace-relative UTF-8 CSV up to 1 MiB or NumPy file). Use 1–10,000 records,
  unique headers, and numeric values for Y and histogram X. Referenced files
  stay on disk. File changes refresh in the viewer. Inline rows belong to one node.
- Bar plots (`kind: "bar"`) treat X as labels in first appearance order and
  sum numeric Y by label. Optional `color` stacks totals by category, with
  positive and negative totals on opposite sides of zero.
- Scatter, line and box use X and Y. Lines connect observations in ascending
  numeric X order or input order for labels. Box plots group by X.
  Optional `color` splits series by category. Histograms stack counts and
  accept 1–200 bins (default 15). All recipes accept a title.
- Functions sample 801 points over an increasing domain (default −10 to 10).
  Use x, pi, e, parentheses, + - * / ^ and unary sin, cos, tan, sqrt, abs,
  log (natural) or exp. Write multiplication explicitly. The browser checks
  expressions and CSV column mappings at render time. Check the rendered plot
  for missing columns, invalid expressions or discontinuities.

## Export a snapshot

```sh
chalkboard snapshot --board research --output /tmp/research.json --json
chalkboard snapshot --board research --output /tmp/research.svg --json
```

Use a new `.json` or `.svg` path outside `.chalkboard/`. Existing files, symlinks, and referenced sources are protected. Export returns `{output, revision}`. SVG fits all nodes and may embed source images. It preserves stripes and approximates cardstock with the solid fill color. It shows graphs and training charts as labels, omits live editors and text previews, approximates label wrapping, and fails with `UNSUPPORTED_SNAPSHOT` for cropped images. Use JSON for exact state.

## Open a viewer for the user

```sh
chalkboard view research --background --no-browser --json
chalkboard preview status --board research --json
```

For JSON viewer output, use `--background`. Repeat the same command to reuse a running preview. To keep another board open alongside it, run the command with the other board's name. Each new viewer started by `view` or `new` tries port 8743, then uses a free port if it's busy. Read the port from `local_url`. Use `--port 0` for any free port or a nonzero `--port` to require that port at startup.

Check `running` and share the complete `local_url` or, for remote access, `public_url`. Add `--tunnel` to `view` for a temporary Cloudflare link (`cloudflared` required). To stop the preview or switch modes, first run `chalkboard preview stop --board research --json`. Restarting generates a fresh login link.

**Anyone with the link** can browse workspace files, edit boards, and save eligible Markdown files. Share it only with the intended user.

## HTTP clients

Start a viewer and use the server address it reports. All endpoints below require authentication.

- **Scripts** can read the login URL’s `token` query parameter and send `Authorization: Bearer TOKEN`.
- **Browsers** can open the login URL and retain the session cookie. Send changes from the viewer’s own origin.

URL-encode query values. HTTP returns successful JSON results directly, without the CLI’s `data` wrapper. Errors use `{"error":{"code":"CODE","message":"..."}}` with an HTTP error status.

| Method and path | Result or request |
| --- | --- |
| `GET /api/boards` | List board metadata |
| `GET /api/board?board=NAME` | Full board and source availability |
| `POST /api/command?board=NAME` | Shared command object as JSON, returning the full board |
| `GET /api/files?path=PATH` | Workspace entries with `name`, absolute `path`, relative `workspace_path`, `directory`, and preview `kind`, plus breadcrumbs. An omitted path selects the workspace root |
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

| Preview | Contents and limits |
| --- | --- |
| Text | First 1 MiB as UTF-8 |
| PNG, JPEG, GIF, WebP, BMP | Up to 32 MiB per file |
| HEIC, HEIF | Primary photo as `image/jpeg`. Sources over 32 MiB return `SOURCE_TOO_LARGE`. Invalid photos, images over 64 megapixels and missing photo libraries return `IMAGE_PREVIEW_UNAVAILABLE`. |
| PDF (`.pdf`) | Original `application/pdf` bytes up to 64 MiB, otherwise `SOURCE_TOO_LARGE` |
| PowerPoint (`.pptx`) | One read-only slide as JSON with its displayed `slide`, total `count`, dimensions in points, background, positioned `elements` and embedded `images`. |
| [Training logs](#training-metrics) | JSON scalar series with raw counts and bounded points |
| [NumPy arrays](#numpy-nodes) | One page of display values and slice metadata, or graph rows with `plot=1` |
| Word (`.docx`) | Read-only JSON blocks |
| Excel (`.xlsx`) | Sheet names and one visible worksheet, up to 200 rows and 40 columns. Cells show saved results or formula text. Append `&sheet=0` for the first sheet or use another zero-based index. |

Office previews accept files up to 32 MiB with XML parts up to 4 MiB each. Check `truncated` for partial results.

### PowerPoint nodes

Adding a `.pptx` creates a `powerpoint` node measuring 24 × 20 world units. Each node remembers its own one-based `slide` and `powerpoint_view`. Older nodes without a view setting use `slide` and keep their saved size. Set both fields on add or update to jump to a slide in continuous vertical scroll view. The viewer's arrows and direct jumps save the slide in either view. Scrolling alone changes only the local indicator. Switching views in the viewer saves the visible slide. Explicit jumps and view changes support board undo and redo and leave the presentation untouched. SVG snapshots show the filename and requested slide number.

```sh
chalkboard command --board research --json '{"op":"add","node":{"file":"briefing.pptx","slide":2}}'
chalkboard snapshot --board research --json
chalkboard nodes update --board research --id NODE_ID --changes '{"powerpoint_view":"scroll","slide":3}' --json
```

Use the ID from the add result in place of `NODE_ID`. To inspect the deck without changing the board, read `/api/source` for the saved slide or `/api/file-preview` for slide 1. Append `&slide=2` to either request to choose a slide. An invalid number returns `INVALID_SLIDE`. Requests past the end show the final slide and preserve the saved number.

Previews approximate text, shapes, tables and embedded PNG, JPEG and GIF images. Charts, animations and linked media are omitted. Encrypted or damaged decks can return `OFFICE_PREVIEW_UNAVAILABLE`. Older `.ppt` files remain collapsed cards.

### PDF nodes

Adding a PDF creates a `pdf` node with a default width of 18 and height of 27 world units. Read its one-based `page` and `pdf_view` in board state. Older nodes without `pdf_view` use `page` mode. Set both fields together to open continuous scrolling at a particular page. Scrolling alone updates only the local indicator. Explicit jumps and view switches save the page. Page changes use board undo and never modify the source. Each node can reference a different page. The viewer displays the last page if the requested page exceeds the document length, leaving the stored request unchanged. Password-protected documents have no preview.

```sh
chalkboard nodes add --board research --file report.pdf --json
chalkboard nodes update --board research --id NODE_ID --changes '{"pdf_view":"scroll","page":2}' --json
```

### Save a Markdown source

This replaces the contents of a workspace `.md` file on disk.

1. Read `/api/source` and keep its `X-Markdown-Version` header.
2. POST `{"text":"Replacement Markdown","version":"VERSION_FROM_HEADER"}` to `/api/markdown` with the same board and node ID. Include an `Origin` header matching the viewer origin.
3. Keep the returned `version` for the next save. On `SOURCE_CHANGED` (409), preserve your draft, reload the file and reconcile before retrying.

Both versions must fit in 1 MiB of UTF-8 with uniform LF or CRLF endings. Saves preserve the original BOM and line endings. Read-only files and hard links are rejected.

## Load this guide in future sessions

Run `chalkboard guide` from any directory to read the Markdown guide for the installed executable, even before initialization. `chalkboard guide --json` returns the Markdown string in `data`. After `chalkboard setup`, invoke `$chalkboard` in Codex or `/chalkboard` in Claude Code. Other clients can run the same guide command directly. Old copies under `.chalkboard/` may be stale.
