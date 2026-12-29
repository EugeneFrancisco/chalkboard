# Chalkboard

A local spatial workspace for files. This repository contains the development version of the `chalkboard` program. Each directory you initialize gets its own `.chalkboard/` state folder; source files stay where they are.

The first prototype runs on Python 3.10+ with no additional Python dependencies or frontend build step. Linux is tested here. macOS and Windows use the same portable Python code, but native platform validation is still pending.

## Open it remotely through Cloudflare

On the Linux machine reached over SSH:

```sh
cd /move/u/eugenef/chalkboard
python3 scripts/install_cloudflared.py
export PATH="$PWD/bin:$PATH"
python3 scripts/create_demo.py /tmp/chalkboard-demo
chalkboard -C /tmp/chalkboard-demo view demo --tunnel --background --no-browser
```

Open the complete **Public** URL printed by the command in your Mac's browser. The background preview continues after this terminal exits. Use `chalkboard -C /tmp/chalkboard-demo preview status --board demo` to retrieve its live link, and `preview stop --board demo` to stop it. Restarting a stopped preview creates a new link. This gives token-authenticated access to the same Linux files and board without SSH port forwarding. See [remote previews](docs/REMOTE_PREVIEWS.md) for reusable commands, alternate executables, access boundaries, and troubleshooting.

## Run locally or through SSH forwarding

On the Linux development machine:

```sh
cd /move/u/eugenef/chalkboard
export PATH="$PWD/bin:$PATH"
python3 scripts/create_demo.py /tmp/chalkboard-demo
chalkboard -C /tmp/chalkboard-demo view demo --no-browser
```

Keep that command running. It prints a localhost URL containing a session token. In a **new terminal on your Mac**, forward the port through SSH:

```sh
ssh -N -L 8743:127.0.0.1:8743 YOUR_USERNAME@visionlab20.stanford.edu
```

Open the **complete URL printed by the Linux command** in your Mac's browser. It looks like `http://localhost:8743/?board=demo&token=...`. The token is exchanged for a session cookie and removed from the address bar. Reopening the server generates a new token. The board references Linux files while you view it this way.

If local port 8743 is busy, use `-L 8744:127.0.0.1:8743` and change only the URL's port to 8744. If the Linux port is busy, start the viewer with `--port 8745` and forward to that port. Use Ctrl+C to stop either the server or SSH forwarding.

The development launcher works from any directory once `bin/` is on PATH. The PATH change above applies to that shell. For a conventional installation in an environment with pip:

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .
```

On Windows, activate with `.venv\Scripts\activate` and use the installed console command; the `bin/chalkboard` shell launcher is intended for Linux/macOS. Python installation and Windows behavior have not yet been validated. On your Mac, clone this repository and install it to work with files on the Mac itself.

## Your own directory

```sh
mkdir -p /tmp/my-workspace
cd /tmp/my-workspace
chalkboard init
chalkboard new research --no-browser
```

`new` creates a named board and starts its server. Use `--no-open` to create without starting a server. To resume later, use `chalkboard view research --no-browser`. `chalkboard ls` lists boards. Every board-specific agent command requires `--board NAME`.

## Using the canvas

| Action | Input |
| --- | --- |
| Select | Single click; Shift-click adds/removes selection |
| Edit board text or a shape label | Double click; Escape returns to the board |
| Finish a text node | Enter; Shift+Enter inserts a newline |
| Move nodes | Drag selected nodes |
| Select a region | Drag empty canvas; only fully enclosed nodes qualify |
| Pan | Two-finger scroll; Space-drag or middle-button drag |
| Zoom | Trackpad pinch / Ctrl+wheel, or bottom-right controls |
| Resize selection | Drag a corner or edge to resize node windows. Images and videos scale proportionally. |
| Context actions | Right click for grouping, collapse/expand, layer order, and removal. A single expanded image also offers Crop image. |
| Undo/redo | Toolbar arrows or Command/Ctrl+Z and Shift+Command/Ctrl+Z in board focus |
| Add file references | Folder toolbar button opens the server's directory picker |

Use T then click the canvas to type; choose a shape tool then drag its bounds. Contextual font, independent font/border/fill colors, alignment, and image cropping expand the same top toolbar. Right click to adjust layer order. Two-finger scrolling pans the board when the preview fits in the direction of the gesture. Drag a preview's body or header to move the node. Crop images directly on the board. Files and folders can be dragged from either folder window onto the canvas. Use the × in the window header to close it. File picker paths refer to the machine running the server. Browser drag and drop of files from your Mac cannot provide a Linux source path; use the picker or CLI instead.

## Agent commands

The installed agent usage guide is `.chalkboard/AGENTS.md`. `chalkboard init` creates or refreshes it from the packaged [client guide](chalkboard/AGENTS.md).

Initialization also exports `CLAUDE.md`, `GEMINI.md`, and `.github/copilot-instructions.md` inside `.chalkboard/`, each referencing the shared guide. When launching an agent from the workspace root, ask it to read `.chalkboard/AGENTS.md` or reference that path in your existing workspace instructions. Automatic discovery depends on the client.

```sh
chalkboard -C /tmp/my-workspace nodes add --board research --text 'Next steps' --x 0 --y 0 --json
chalkboard -C /tmp/my-workspace nodes add --board research --file reports/results.csv --x 12 --y 0 --json
chalkboard -C /tmp/my-workspace nodes list --board research --json
chalkboard -C /tmp/my-workspace describe --board research 'Results and notes'
chalkboard -C /tmp/my-workspace command --board research --json \
  '{"op":"batch","commands":[{"op":"add","node":{"type":"shape","shape":"ellipse","text":"Review","x":3,"y":8}},{"op":"describe","description":"Ready for review"}]}'
chalkboard -C /tmp/my-workspace snapshot --board research --output /tmp/research.json
chalkboard -C /tmp/my-workspace snapshot --board research --output /tmp/research.svg
```

Node commands return IDs. `nodes move`, `nodes resize`, and `nodes update` accept `--id`. `nodes remove/collapse/expand/group/ungroup` accept `--id ID [ID ...]`. Use `chalkboard ... --help` for arguments. `--json` returns `{ "ok": true, "data": ... }` or `{ "ok": false, "error": { "code": ..., "message": ... } }`; command failures exit with status 1. Argument syntax errors use argparse's standard stderr output/status 2.

World positions use a node's top-left corner; one lattice unit is 24 CSS pixels at zoom 1. Positive x points right and positive y points down. Zoom and pan do not change node coordinates.

## What works and what comes next

The prototype includes named boards, transactional layout persistence, text/shapes, image, video, and read-only text/code/CSV previews, folder browsing, file reference cards, selection and transforms, grouping, collapse/expand, board undo/redo, structured commands, atomic batches, and JSON/SVG snapshots. The viewer polls for CLI changes and source changes every two seconds while idle.

Word `.docx` and Excel `.xlsx` files open as read-only nodes. Word shows the document body, and Excel shows a grid with tabs for visible worksheets. Add either format through the file picker or CLI. For an existing collapsed Office card, right-click and choose **Expand node**.

Office editing, graphs, ML adapters, native file drop, robust move/rename tracking, PNG snapshot capture, font bundling, and permanent remote deployment remain future work. Unsupported files appear as collapsed reference cards. Temporary token-authenticated Cloudflare previews are available with `--tunnel`. Double-click a workspace Markdown preview to edit its source. Click outside or press Escape to save and return to reading. Cmd/Ctrl-S saves while editing. Deleted files display missing-source placeholders. Moved files currently need a new reference. See [docs/PROTOTYPE.md](docs/PROTOTYPE.md) for preview and snapshot details.

Board state and history live in `.chalkboard/state.sqlite3`. Per-board `metadata.json` files are derived exports regenerated from committed state; use the CLI/API to change descriptions. The development version loads program assets from this repository or installed package. Copying only `.chalkboard/` is not yet a standalone application distribution.

## Development and checks

```sh
python3 -m unittest discover -s tests -v
```

Tests use disposable directories and cover persistence, source integrity, geometry, revisions, concurrency, CLI behavior, and HTTP integration. Optional browser checks are described in [tests/README.md](tests/README.md).

See [AGENTS.md](AGENTS.md) for coding/testing agent routes and [docs/DESIGN.md](docs/DESIGN.md) for the full product target. [docs/PROTOTYPE.md](docs/PROTOTYPE.md) records the first implementation's scope and decisions.
