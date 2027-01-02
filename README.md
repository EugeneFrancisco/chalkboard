# Chalkboard

A local spatial workspace for files. This repository contains the development version of the `chalkboard` program. Each directory you initialize gets its own `.chalkboard/` state folder; source files stay where they are.

## Install for development

Use Python 3.10+ on the machine that holds your files. From the checkout root, install Chalkboard with NumPy, Pillow and pillow-heif. The browser needs no build step.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .
```

Activate the environment again in new shells. On Windows, use `.venv\Scripts\activate` and the installed console command. Linux is tested here. Native macOS and Windows validation is pending.

## Open it remotely through Cloudflare

On the Linux machine reached over SSH:

```sh
cd /move/u/eugenef/chalkboard
. .venv/bin/activate
python3 scripts/install_cloudflared.py
python3 tests/workspace.py
python3 tests/workspace.py demo --tunnel
```

The first command after installation lists the [test templates](tests/README.md). The second opens a fresh copy of `demo` with an empty `default` board. Open the complete **Public** URL on your laptop. The background preview survives terminal exit. The helper prints the workspace path and the exact status and stop commands. See [remote previews](docs/REMOTE_PREVIEWS.md) for access and troubleshooting.

## Run locally or through SSH forwarding

On the Linux development machine:

```sh
cd /move/u/eugenef/chalkboard
. .venv/bin/activate
python3 tests/workspace.py demo --view
```

Keep that command running. It prints a localhost URL containing a session token. In a **new terminal on your Mac**, forward the port through SSH. Replace both occurrences of `8743` with the port in the printed URL.

```sh
ssh -N -L 8743:127.0.0.1:8743 YOUR_USERNAME@visionlab20.stanford.edu
```

Open the **complete URL printed by the Linux command** in your Mac's browser. It looks like `http://localhost:8743/?board=default&token=...`. The token is exchanged for a session cookie and removed from the address bar. Reopening the server generates a new token. The board references Linux files while you view it this way.

If port 8743 is busy on your Mac and the viewer uses 8743 on Linux, use `-L 8744:127.0.0.1:8743` and change only the URL's port to 8744. Use Ctrl+C to stop either the server or SSH forwarding.

## Your own directory

```sh
mkdir -p /tmp/my-workspace
cd /tmp/my-workspace
chalkboard init
chalkboard new research --no-browser
```

`chalkboard init` creates `.chalkboard/.gitignore` with a single `*` rule so Git ignores local boards, history, and preview credentials. Run it again in an older workspace to add the rule without resetting your boards. It leaves existing ignore files alone. Files Git already tracks stay tracked.

`new` creates a named board and starts its server. Use `--no-open` to create without starting a server. To resume later, use `chalkboard view research --no-browser`. `chalkboard ls` lists boards.

To open another board alongside the first, run `chalkboard new notes` or `chalkboard view notes` in another terminal. Each viewer tries port 8743 first and automatically gets a free port if it's busy. Use the link printed for each board. Pass `--port 8744` to require a specific port or `--port 0` to let the system choose from the start.

## Using the canvas

| Action | Input |
| --- | --- |
| Select | Single click; Shift-click adds/removes selection |
| Edit board text or a shape label | Double click or select one node and press Enter to highlight its text. Escape returns to the board. |
| Copy nodes | Select one or more nodes and press Command/Ctrl+C or right-click the selection and choose Copy. |
| Paste nodes | Move the pointer and press Command/Ctrl+V or right-click blank canvas and choose Paste. |
| Toggle bold or italic on notes and shape labels | Command/Ctrl+B or Command/Ctrl+I, while selected or editing |
| Finish a text node | Enter; Shift+Enter inserts a newline |
| Draw an arrow | Press A, click the first point, move the pointer and click the second point. Dragging also works. Snap to borders or hold Alt/Option to keep a tip free. |
| Edit an arrow | Select the line, drag round endpoints or open Arrow style to change the heads and choose snake mode. Drag square handles to adjust turns. |
| Move nodes | Drag selected nodes |
| Select a region | Drag empty canvas; only fully enclosed nodes qualify |
| Pan | Two-finger scroll; Space-drag or middle-button drag |
| Zoom | Trackpad pinch / Ctrl+wheel, or bottom-right controls |
| Find text | Command/Ctrl+F searches the selection or, with nothing selected, the whole board. Press Enter or click Search, then click a match or press Enter to visit it. Escape closes search. |
| Fit all nodes | Press F or click the four corners beside the zoom controls |
| Show or hide the minimap | Click the map beside Fit. The rectangle tracks your view. A gray dot points toward it when it leaves the map. |
| Resize selection | Drag a corner or edge to resize node windows. Images and videos scale proportionally. |
| Context actions | Right click for grouping, collapse/expand, layer order, and removal. A single expanded image also offers Crop image. |
| Undo/redo | Toolbar arrows or Command/Ctrl+Z and Shift+Command/Ctrl+Z in board focus |
| Add file references | Folder toolbar button opens the server's directory picker |

Paste centers the entire selection at the pointer or the spot you right-clicked. The copies stay selected so you can move them together. File nodes share their original files. The node clipboard lasts until you reload or close the tab.

Press **T** and click to start a note that grows as you type, or drag to draw a fixed text box. Resizing a note also fixes its bounds. Text wraps and shrinks to fit, then returns to your chosen size when space allows. You can zoom the canvas while typing.

New photo frames follow the image’s aspect ratio and orientation. HEIC and HEIF photos open in browsers through a JPEG preview created in memory. The original stays untouched. For an older collapsed HEIC card, right-click and choose **Expand node**.

Choose a shape tool and drag to draw it. Select **Excalifont** in the font menu for handwritten notes or shape labels. Open **Shape style** and click a swatch to set the color and fill together. The rows show solid, striped and cardstock fills. The checkerboard clears the fill.

Choose the rainbow swatch at the start of any fill, border or font color row for a custom color. Pick a hue on the vertical strip, then drag the dot in the square to adjust saturation and brightness. Release to apply the color.

Open **A** for text color, bold, italic, underline and strikethrough. The miniature shape beside it opens fill, border color, thickness, line style and rectangle corner options. Right click to adjust layer order. Two-finger scrolling pans the board when the preview fits in the direction of the gesture. Drag a preview's body or header to move the node. Crop images directly on the board. In either folder window, click the arrow beside a folder to show or hide its contents inline. Click the rest of the row to select the folder or double-click to enter it. Drag any visible file or folder onto the canvas to place it there. Use the × in the window header to close it. File picker paths refer to the machine running the server. Browser drag and drop of files from your Mac cannot provide a Linux source path; use the picker or CLI instead.

## Updating and moving a workspace

See [Updates and releases](docs/UPDATES.md) for the development workflow, compatibility rules and first packaged release checklist. If you named your editable installation `chalkboard-dev`, substitute that name for `chalkboard` below. Both names currently use the same workspace in a given directory.

For an editable install, stop any running viewers, pull the changes and reinstall to pick up new dependencies such as NumPy. Then start a fresh viewer from the project. For example, if you installed from `~/chalkboard` and have a board named `research`, run these commands from the project.

```sh
git -C ~/chalkboard pull --ff-only
~/chalkboard/.venv/bin/python -m pip install -e ~/chalkboard
chalkboard view research
```

Stop a foreground viewer with Ctrl+C or a background viewer with `chalkboard preview stop --board research` before updating. A browser reload alone leaves the old server running.

`view` and `new` refresh the workspace automatically. To upgrade without starting a viewer, run `chalkboard init`. The first upgrade from storage version 1 backs up the database to `.chalkboard/state-v1-*.sqlite3` and converts workspace paths in all boards and undo/redo history. Older installations cannot open the upgraded database.

**Upgrade in the original location before moving a project.** Move the entire directory, including the hidden `.chalkboard/` folder. References inside it follow the workspace. External sources keep their absolute paths.

**Moving files inside the workspace.** After updating, open your existing workspace or run `chalkboard init` once while the files are still in place. You can then move or rename files and folders on the same filesystem, even while the viewer is closed. Chalkboard looks for them when you reopen the board or when the viewer next refreshes. On macOS it asks the system to resolve saved file bookmarks before scanning the workspace. During a brief interruption it keeps the previous preview on screen. Deleted files and files moved outside the workspace eventually show a missing-file message.

Editors that save by replacing a file at the same path are supported. If an editor replaces a file and you move it before Chalkboard sees the replacement, the new file may need to be added again.

After an update adds a preview for an existing file card, right-click the card and choose **Expand node**. Its layout stays unchanged until you expand it.

## Agent commands

Run `chalkboard setup` once as your normal user, without sudo, on the machine where your coding agent runs. This installs the same skill for both agents across projects. Make sure the agent can run `chalkboard` on its PATH.

| Agent | User skill directory | Example prompt |
| --- | --- | --- |
| Codex | `~/.agents/skills/chalkboard/` | `$chalkboard List the boards in this project.` |
| Claude Code | `~/.claude/skills/chalkboard/` | `/chalkboard List the boards in this project.` |

Run `chalkboard init` once in each project root. Both skills run `chalkboard guide` to read the full [client guide](chalkboard/AGENTS.md) bundled with the executable on PATH. Updating the checkout for an editable install or upgrading the installed package updates the guide for every project. You can also run `chalkboard guide` before initialization or ask another client, including Gemini or Copilot, to run it.

**Upgrading from a version that used `.chalkboard/AGENTS.md`?** Run `chalkboard setup` once to replace the old skill. It reports each result, preserves unrelated files and refuses to replace an unmarked `SKILL.md` or follow symlinks under your home directory. If one integration fails, the other can still succeed.

Chalkboard no longer writes agent instructions inside `.chalkboard/`. Existing copies remain untouched and may be outdated. If your own project instructions reference a workspace guide, change that reference to `chalkboard guide`.

## What works and what comes next

The prototype includes named boards, transactional layout persistence, text/shapes, image, video, and read-only text/code/CSV previews, folder browsing, file reference cards, selection and transforms, grouping, collapse/expand, board undo/redo, structured commands, atomic batches, and JSON/SVG snapshots. The viewer polls for CLI changes and source changes every two seconds while idle.

PDFs open as read-only nodes. Right-click a PDF and choose **View PDF in scroll view** for continuous scrolling or **View PDF in page view** for one page at a time. Use the arrows or double-click the current page number, type a destination and press Enter. Each node remembers its view and last explicit page choice across sessions, including when several nodes reference the same PDF. The viewer supports files up to 64 MiB without a password.

PowerPoint `.pptx` files open as read-only slide decks. Right-click and choose **View PowerPoint in scroll view** to scroll vertically or **View PowerPoint in slide view** to see one slide at a time. In either view, click the header arrows or select the node and press Page Up or Page Down. To jump to a slide, double-click the slide number, type a number and press Enter. Each node remembers its view and last explicit slide choice independently. The preview supports decks up to 32 MiB and approximates common layouts, shapes, text, tables and embedded images. Charts and animations are omitted.

Word `.docx` and Excel `.xlsx` files open as read-only nodes. Word shows the document body, and Excel shows a grid with tabs for visible worksheets. Add either format through the file picker or CLI. For an existing collapsed Office card, right-click and choose **Expand node**.

Add a `.npy` or `.npz` file to browse a read-only [NumPy array](docs/PROTOTYPE.md#numpy-arrays). For an archive, choose the array by name. For three or more dimensions, choose **Rows** and **Columns** at the bottom left, then enter a zero-based index for each remaining dimension. For example, choosing **D2** and **D4** and fixing **D1** at 1 and **D3** at 2 shows `a[1, :, 2, :]`. Each node remembers its own slice.

For live training curves, add a local TensorBoard `events.out.tfevents.*`, W&B `run-*.wandb` or `wandb-history.jsonl` file. Choose **Metrics** to overlay tags, click a legend swatch to set its color, or use the smoothing and zoom controls. The [humanoid replay](tests/README.md#replay-training-logs) exercises both types without a training job. See [agent commands and limits](chalkboard/AGENTS.md#training-metrics).

Use **Add graph** to plot a table, a workspace CSV or NumPy file, or a function. Drag a CSV or NumPy node onto **Add graph** to fill in the link and use the current array slice. Choose [**Bar plot**](docs/PROTOTYPE.md#graphs) to total a numeric column by category. Double-click a graph to edit it.

Double-click a workspace Markdown preview to edit its source. Click outside or press Escape to save and return to reading. Cmd/Ctrl-S saves while editing. Temporary token-authenticated Cloudflare previews are available with `--tunnel`. See the client guide for [previews](chalkboard/AGENTS.md#open-a-viewer-for-the-user) and [snapshots](chalkboard/AGENTS.md#export-a-snapshot).

Unsupported files appear as collapsed reference cards. Deleted files display missing-source placeholders. Office editing, PyTorch support, native file drop, cross-volume move tracking, PNG snapshot capture and permanent remote deployment remain [future work](docs/OPEN_QUESTIONS.md).

Board state and history live in `.chalkboard/state.sqlite3`. Per-board `metadata.json` files are derived exports regenerated from committed state. Use the CLI/API to change descriptions. The checkout or installed package supplies the program and web assets.

## Development and checks

```sh
python3 -m unittest discover -s tests -v
```

Tests use disposable directories and cover persistence, source integrity, geometry, revisions, concurrency, CLI behavior, and HTTP integration. Optional browser checks are described in [tests/README.md](tests/README.md).

See [AGENTS.md](AGENTS.md) for coding/testing agent routes and [docs/DESIGN.md](docs/DESIGN.md) for the full product target. [docs/PROTOTYPE.md](docs/PROTOTYPE.md) records the first implementation's scope and decisions.
