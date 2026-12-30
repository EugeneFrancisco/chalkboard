# Chalkboard

A local spatial workspace for files. This repository contains the development version of the `chalkboard` program. Each directory you initialize gets its own `.chalkboard/` state folder; source files stay where they are.

The first prototype runs on Python 3.10+ with no additional Python dependencies or frontend build step. Linux is tested here. macOS and Windows use the same portable Python code, but native platform validation is still pending.

## Open it remotely through Cloudflare

On the Linux machine reached over SSH:

```sh
cd /move/u/eugenef/chalkboard
python3 scripts/install_cloudflared.py
python3 tests/workspace.py
python3 tests/workspace.py demo --tunnel
```

The first command after installation lists the [test templates](tests/README.md). The second opens a fresh copy of `demo` with an empty `default` board. Open the complete **Public** URL on your laptop. The background preview survives terminal exit. The helper prints the workspace path and the exact status and stop commands. See [remote previews](docs/REMOTE_PREVIEWS.md) for access and troubleshooting.

## Run locally or through SSH forwarding

On the Linux development machine:

```sh
cd /move/u/eugenef/chalkboard
export PATH="$PWD/bin:$PATH"
python3 tests/workspace.py demo --view
```

Keep that command running. It prints a localhost URL containing a session token. In a **new terminal on your Mac**, forward the port through SSH:

```sh
ssh -N -L 8743:127.0.0.1:8743 YOUR_USERNAME@visionlab20.stanford.edu
```

Open the **complete URL printed by the Linux command** in your Mac's browser. It looks like `http://localhost:8743/?board=default&token=...`. The token is exchanged for a session cookie and removed from the address bar. Reopening the server generates a new token. The board references Linux files while you view it this way.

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

`new` creates a named board and starts its server. Use `--no-open` to create without starting a server. To resume later, use `chalkboard view research --no-browser`. `chalkboard ls` lists boards.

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

Run `chalkboard init` to install or refresh the [client guide](chalkboard/AGENTS.md). From the workspace root, ask the agent to read `.chalkboard/AGENTS.md` for shell examples and the CLI and HTTP reference.

## What works and what comes next

The prototype includes named boards, transactional layout persistence, text/shapes, image, video, and read-only text/code/CSV previews, folder browsing, file reference cards, selection and transforms, grouping, collapse/expand, board undo/redo, structured commands, atomic batches, and JSON/SVG snapshots. The viewer polls for CLI changes and source changes every two seconds while idle.

PDFs open as read-only nodes. Right-click a PDF and choose **View PDF in scroll view** for continuous scrolling or **View PDF in page view** for one page at a time. Use the arrows or double-click the current page number, type a destination and press Enter. Each node remembers its view and last explicit page choice across sessions, including when several nodes reference the same PDF. The viewer supports files up to 64 MiB without a password.

Word `.docx` and Excel `.xlsx` files open as read-only nodes. Word shows the document body, and Excel shows a grid with tabs for visible worksheets. Add either format through the file picker or CLI. For an existing collapsed Office card, right-click and choose **Expand node**.

Office editing, graphs, ML adapters, native file drop, robust move/rename tracking, PNG snapshot capture, font bundling, and permanent remote deployment remain future work. Unsupported files appear as collapsed reference cards. Temporary token-authenticated Cloudflare previews are available with `--tunnel`. Double-click a workspace Markdown preview to edit its source. Click outside or press Escape to save and return to reading. Cmd/Ctrl-S saves while editing. Deleted files display missing-source placeholders. Moved files currently need a new reference. See the [client guide](chalkboard/AGENTS.md#snapshots-and-a-viewer-for-the-user) for preview and snapshot details.

Board state and history live in `.chalkboard/state.sqlite3`. Per-board `metadata.json` files are derived exports regenerated from committed state; use the CLI/API to change descriptions. The development version loads program assets from this repository or installed package. Copying only `.chalkboard/` is not yet a standalone application distribution.

## Development and checks

```sh
python3 -m unittest discover -s tests -v
```

Tests use disposable directories and cover persistence, source integrity, geometry, revisions, concurrency, CLI behavior, and HTTP integration. Optional browser checks are described in [tests/README.md](tests/README.md).

See [AGENTS.md](AGENTS.md) for coding/testing agent routes and [docs/DESIGN.md](docs/DESIGN.md) for the full product target. [docs/PROTOTYPE.md](docs/PROTOTYPE.md) records the first implementation's scope and decisions.
