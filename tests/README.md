# Tests

[Install Chalkboard](../README.md#install-for-development) and activate the environment before running these commands. For the Linux agent harness, create the environment with `/usr/bin/python3` so the codec wheels match the sandbox interpreter.

## Test one desktop

Run from the repository root. The first command lists the available [templates](fixtures/). Choose one of the following modes for each test.

```sh
python3 tests/workspace.py
python3 tests/workspace.py demo --view
python3 tests/workspace.py graphs --tunnel
```

Each invocation with a name copies that template into a unique temporary directory, runs this checkout's `init` and `new default --no-open`, and prints the path. The board starts empty. Run again after a code change for fresh exports. Manual copies survive viewer shutdown so you can inspect them. Remove the printed copy when finished.

- **Local** — `--view` prints a login link and runs until Ctrl+C.
- **Remote** — [install cloudflared](../docs/REMOTE_PREVIEWS.md) once. `--tunnel` picks a free port and prints the background preview's Public login link and status and stop commands. Keep the link private. Stop the preview before removing the copy.
- **CLI only** — omit both flags to capture just the path. For example, to reuse the same copy across commands, run

```sh
workspace=$(python3 tests/workspace.py markdown)
bin/chalkboard -C "$workspace" view default --no-browser
```

| Template | Contents |
| --- | --- |
| `demo` | Mixed sample-files desktop, also used for button tests |
| `graphs` | Drift and harvest CSVs |
| `markdown` | Field notes with an embedded image and intentionally invalid math |
| `presentations` | Three-slide PowerPoint deck with a title layout, embedded bell curve and editable source shapes |
| `spreadsheets` | Packing list, trail distance and trip budget workbooks |
| `video` | Muted dog beach clip with attribution in the MP4 metadata |
| `general-directory` | Retreat planning documents and media |
| `code-directory` | Code project |
| `humanoid-walking` | Stride robotics lab with 18 policies, [TensorBoard and W&B logs](#replay-training-logs), evaluation data, Python modules, review packet and duplicated Unitree G1 videos |
| `paper-directory` | Research papers, notes and draft |

Add a source-only directory under `tests/fixtures/` to make it available to both tools. Restart the harness to discover new tabs. Keep templates free of symlinks, credentials and `.chalkboard/` at every level. Never initialize a template in place. For the optional prearranged layout, `python3 scripts/create_demo.py /path/to/disposable-copy` still builds a populated `demo` board from the same sources.

### Replay training logs

Put Quiet (TensorBoard) beside Braced (W&B) in a fresh desktop.

```sh
workspace=$(python3 tests/workspace.py humanoid-walking)
echo "$workspace"
bin/chalkboard -C "$workspace" nodes add --board default --file tensorboard/quiet/events.out.tfevents.1797349924.quiet --x -23 --y -7
bin/chalkboard -C "$workspace" nodes add --board default --file wandb/offline-run-20261204_223822-s84041/run-s84041.wandb --x 1 --y -7
bin/chalkboard -C "$workspace" view default --no-browser
```

Open the printed login link. In a second terminal, run `python3 tests/training_logs.py replay /path/to/humanoid-walking` with the printed workspace path. This rewinds both disposable logs and appends chunks every two seconds, including splits within records. Both charts should progress to step 2000 without a reload. Repeat after an interruption to restore the full logs.

The two SDK-generated files use synthetic measurements from Quiet seed 11 and Braced seed 47. Check `train/reward`, `train/power_w`, `train/speed_mps` and `train/fall_rate` against each run's `metrics.csv`. The generator adds simulated `train/loss` and a sparse `eval/return` every 100 steps. Only regeneration requires SDKs. To reproduce the files separately, install `tensorboard==2.22.0` and `wandb==0.19.11` in a disposable Python environment and run `python tests/training_logs.py generate /path/to/new-directory`.

## Interactive agent harness

On Linux with user namespaces, Bubblewrap, and a signed-in standalone Codex CLI on PATH, run from this checkout:

```sh
python3 tests/agent_harness/serve.py
```

Run `python3 tests/agent_harness/smoke.py` to check sandbox skill installation, prompt forwarding, folder isolation, empty boards, board selection, and reset with a simulated agent and real viewers.

Each agent run calls `chalkboard setup` in its own temporary home before starting Codex. This installs the checkout’s skill for Codex and Claude Code without reading or changing your personal skills. The harness runs Codex. To invoke the skill explicitly, try `$chalkboard Show the TensorBoard and W&B training curves side by side.` in **humanoid-walking**.

After editing the checkout that runs the harness, click **Reset** in the tab you want to test. Each reset runs the checkout's current `chalkboard init` and `chalkboard new default --no-open` in a fresh working copy. This picks up uncommitted export changes without restarting the server. Other tabs keep their existing files until you reset them. Changes to the Python harness itself require restarting it.

Open the printed login URL. For remote use, install the [preview client](../docs/REMOTE_PREVIEWS.md) and add `--tunnel`. Anyone with the full link can run prompts on your account. Ctrl+C stops the server and discards the copies.

The harness prints the public login URL after it reaches this server through the tunnel. If the hostname fails to resolve, forward the printed local port from your laptop with `ssh -N -L 8750:127.0.0.1:8750 USER@HOST` and open the complete local login URL. Replace both occurrences of 8750 with the server port if you changed it.

Each tab starts with a disposable copy of a directory under [fixtures](fixtures/) and an empty board named `default`. The harness expects a Linux system with a merged /usr, Python 3.10+, and Codex with permission profiles and file-based login. It accepts a system bwrap or a local binary at `.tools/usr/bin/bwrap`.

Choose a model (GPT-6 Luna by default) and enter a prompt. For example, try “Use the files in this directory to make a Chalkboard for planning our team retreat.” Each run starts a fresh Codex session with the exact prompt. To test discovery, omit any hint about the installed guide. For a control, ask it to run `chalkboard guide` first. The embedded viewer opens the most recently changed board. The count reflects the end of the run. Reloading keeps each workspace. **Reset** replaces the active copy, including any file edits, once its run finishes.

The agent and viewer use separate Bubblewrap processes. Each mounts only its own workspace, the runtime and Chalkboard software, with private temporary storage. Codex uses a read-only login mount hidden from its tools by a filesystem deny rule. Networking is shared with the host, including loopback. Use trusted prompts. Runs time out after 15 minutes.

## Automated checks

Run the service, persistence, and CLI checks from the repository root:

```sh
python3 -m unittest discover -s tests -v
```

GitHub Actions uses `python scripts/run_tests.py` to run the same discovery suite and publish failing test tracebacks as check annotations and in the job summary. This makes failures readable without downloading the full runner logs.

### Browser checks

`browser_smoke.py` is an optional real Chromium acceptance check. It creates an isolated temporary directory, source fixtures, board, and localhost server on an ephemeral port; it never edits an existing user board. It begins by opening the login link from a different site to verify cookie/redirect behavior. It covers armed text placement and shape drag creation, independent font/border/fill colors and alignment in the unified toolbar, stable shape text during editing, selection without native highlighting, full-enclosure marquees, free corner and edge resizing, grouped transforms and layer ordering, undo/redo, the workspace-only folder picker with SVG folder icons and file selection, native text and CSV scrolling without node dragging, Markdown scroll position during editing, scroll-offset retention through saves, preview pinch-to-board zoom routing, source changes/deletion, proportional image resizing and inline canvas cropping with source-byte preservation, metadata, polling, stale-mutation rejection, and reload persistence. It also delays text-creation responses to verify immediate Unicode typing, Backspace, Enter, and cancellation before acknowledgment; cropped-photo geometry is checked against the actual non-square source dimensions. It rejects uncaught browser exceptions.

Install browser tooling in a separate development environment, then run:

```sh
python3 -m venv /tmp/chalkboard-browser-venv
/tmp/chalkboard-browser-venv/bin/python -m pip install -e . playwright
/tmp/chalkboard-browser-venv/bin/python -m playwright install chromium
/tmp/chalkboard-browser-venv/bin/python tests/browser_smoke.py
```

Add `--headed` when a desktop display is available, or `--screenshot /tmp/chalkboard-smoke.png` to keep a final screenshot. Playwright and Chromium are test tools only; the Chalkboard runtime has no dependency on them. The optional browser scripts are excluded from normal `unittest` discovery.

Run `python3 tests/browser_moving_files.py chromium webkit` with Playwright and both engines installed to check live moves, retention of decoded images through a failed lookup, folder navigation, reopening after a move and the eventual missing-file message.

For deterministic slow-server coverage, also run:

```sh
/tmp/chalkboard-browser-venv/bin/python tests/browser_optimistic.py
```

This suite holds backend commits until explicitly released and verifies visible node frames, actual shape previews, file titles and icons, JPEG and HEIC frame proportions, queued moves/deletions with stable IDs, Unicode typing and Enter while creation is blocked, rejected-add dependency cancellation, failed-save rollback, pre-acknowledgment legacy/independent color consistency, and picker drag/drop/cancel behavior before acknowledgments. It uses disposable fixtures and never edits a user's board.

For focused wheel/crop refinements, run:

```sh
/tmp/chalkboard-browser-venv/bin/python tests/browser_refinements.py
```

This checks preview overflow versus board panning, fixed content thresholds during edge and corner resizing, pinch zoom, the dot-free canvas, crop reentry at several zooms and aspect ratios, crop gestures in exposed image margins, panning and zooming during crop, Apply, Cancel, Reset, undo, single-image right-click eligibility, and the plain close button and its hover state. All source fixtures and boards are disposable.

For board text and shape label editing in WebKit and Chromium, run

```sh
/tmp/chalkboard-browser-venv/bin/python -m playwright install webkit chromium
/tmp/chalkboard-browser-venv/bin/python tests/browser_shape_text.py
/tmp/chalkboard-browser-venv/bin/python tests/browser_editor_zoom.py
/tmp/chalkboard-browser-venv/bin/python tests/browser_text_bounds.py
/tmp/chalkboard-browser-venv/bin/python tests/browser_border_width.py
/tmp/chalkboard-browser-venv/bin/python tests/browser_custom_colors.py
/tmp/chalkboard-browser-venv/bin/python tests/browser_cardstock.py --benchmark
```

The fill check exercises all three swatch rows, mixed selections, undo, movement, resizing and reload. It verifies clipping, transparency, border patterns and reuse of the same vector image at 400% zoom. The optional `--benchmark` reports median worker time to generate a new sheet, including geometry, shading and SVG encoding. It excludes startup, message transfer and display.

| Linux browser on Xeon E5-2660 | 240 × 180 | 800 × 600 |
| --- | ---: | ---: |
| Chromium | 6 ms | 36 ms |
| WebKit | 10 ms | 34 ms |
| Firefox | 14 ms | 52 ms |

The shape check inspects the rendered line after every letter in a diamond, circle and rectangle, then exercises Backspace, Enter and reload. The bounds check covers click and drag placement, wrapping, undo, resizing and re-editing. The border check covers presets, mixed selections, auto-sized notes and SVG output. The zoom check verifies that modified wheel events and zoom buttons change the canvas scale while preserving the caret in both editors. Pass engine names such as `webkit` or `firefox` to run specific installed browsers. Linux WebKit can catch layout regressions shared with Safari. Native macOS Safari and trackpad checks still need a Mac.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_selection.py` in WebKit and Chromium to check that all resize handles fit inside the selection overlay and that pressing the blank canvas restores the original pixels at several zoom levels. It also checks canvas focus after Escape and font-size replacement by double-clicking and typing.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_minimap.py` to compare silhouettes with Fit, drag a node, undo, zoom, and check where the viewport switches to a border dot. It defaults to Chromium and WebKit and accepts engine names as arguments.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_clipboard.py` for Enter-to-edit, keyboard and context-menu copy and paste, pointer placement after camera changes, mixed text and Excel selections, and undo. It defaults to Chromium and WebKit and accepts engine names as arguments.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_folders.py` for inline expansion, keyboard navigation, double-click entry, nested selection and drag placement. It defaults to Chromium and WebKit and accepts engine names as arguments.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_numpy.py` to compare a five-dimensional slice with NumPy, switch archive members, check precision and range hints, undo changes, reload, and page through a matrix. It runs Chromium and WebKit by default.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_graphs.py` for CSV and NumPy drag previews, archive and slice settings, vector histograms, linked bar plots, stacking, inline labels, cancellation, reload and undo. It defaults to Chromium and WebKit and accepts engine names as arguments.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_arrows.py chromium webkit firefox` with the installed engines you want to check. It compares live and saved routes, then exercises drawing, snapping, styles, segment and endpoint dragging, undo, reload, paste and cancellation. The shared cases in `test_arrows.py` cover all 16 pairs of locked sides and free tips in multiple directions.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_find.py` for scoped find, highlighting across formatting, keyboard and card navigation, temporary file views and unchanged history in Chromium and WebKit. Pass engine names to select particular browsers.

Run the Office browser check with `/tmp/chalkboard-browser-venv/bin/python tests/browser_office.py`. It uses the bundled Word and Excel documents to check inline rendering, mouse and keyboard sheet switching, collapsing and reopening the workbook, and source-file integrity.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_powerpoint.py` for slide and scroll views, jumps, number field sizing, single-slide scrollbar checks, keyboard navigation, undo, reload, source integrity and replacement in Chromium and WebKit. Pass engine names to select specific browsers.

Run the PDF check with `/tmp/chalkboard-browser-venv/bin/python tests/browser_pdf.py`. It checks page navigation, scroll view, reload persistence, recovery after a source change, and the number of rendered pages in a long document.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_metrics.py chromium webkit firefox` for live TensorBoard and W&B appends, chart controls, undo, reload and recovery after replacing a log. Pass only installed engines. The test copies the binary fixtures into temporary storage.

Run `/tmp/chalkboard-browser-venv/bin/python tests/browser_sliders.py chromium webkit firefox` to check the circular thumb, press and release animation, dragging at two zoom levels and reduced motion. The video check uses Chromium and Firefox because headless Linux WebKit may lack H.264 support.
