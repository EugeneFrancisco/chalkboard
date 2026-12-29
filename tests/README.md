# Tests

Run the dependency-free service, persistence, and CLI checks from the repository root:

```sh
python3 -m unittest discover -s tests -v
```

GitHub Actions uses `python scripts/run_tests.py` to run the same discovery suite and publish failing test tracebacks as check annotations and in the job summary. This makes failures readable without downloading the full runner logs.

`browser_smoke.py` is an optional real Chromium acceptance check. It creates an isolated temporary directory, source fixtures, board, and localhost server on an ephemeral port; it never edits an existing user board. It begins by opening the login link from a different site to verify cookie/redirect behavior. It covers armed text placement and shape drag creation, independent font/border/fill colors and alignment in the unified toolbar, stable shape text during editing, selection without native highlighting, full-enclosure marquees, free corner and edge resizing, grouped transforms and layer ordering, undo/redo, the workspace-only finder picker with PNG icons and folder selection, Markdown/CSV native scrolling without node dragging, scroll-offset retention through saves, preview pinch-to-board zoom routing, source changes/deletion, proportional image resizing and inline canvas cropping with source-byte preservation, metadata, polling, stale-mutation rejection, and reload persistence. It also delays text-creation responses to verify immediate Unicode typing, Backspace, Enter, and cancellation before acknowledgment; cropped-photo geometry is checked against the actual non-square source dimensions. It rejects uncaught browser exceptions.

Install browser tooling in a separate development environment, then run:

```sh
python3 -m venv /tmp/chalkboard-browser-venv
/tmp/chalkboard-browser-venv/bin/python -m pip install playwright
/tmp/chalkboard-browser-venv/bin/python -m playwright install chromium
/tmp/chalkboard-browser-venv/bin/python tests/browser_smoke.py
```

Add `--headed` when a desktop display is available, or `--screenshot /tmp/chalkboard-smoke.png` to keep a final screenshot. Playwright and Chromium are test tools only; the Chalkboard runtime has no dependency on them. The optional browser scripts are excluded from normal `unittest` discovery.

For deterministic slow-server coverage, also run:

```sh
/tmp/chalkboard-browser-venv/bin/python tests/browser_optimistic.py
```

This suite holds backend commits until explicitly released and verifies visible node frames, actual shape previews, file titles/icons and photo data, queued moves/deletions with stable IDs, Unicode typing and Enter while creation is blocked, rejected-add dependency cancellation, failed-save rollback, pre-acknowledgment legacy/independent color consistency, and picker drag/drop/cancel behavior before acknowledgments. It uses disposable fixtures and never edits a user's board.

For focused wheel/crop refinements, run:

```sh
/tmp/chalkboard-browser-venv/bin/python tests/browser_refinements.py
```

This checks preview overflow versus board panning, fixed content thresholds during edge and corner resizing, pinch zoom, the dot-free canvas, crop reentry at several zooms and aspect ratios, crop gestures in exposed image margins, panning and zooming during crop, Apply, Cancel, Reset, undo, single-image right-click eligibility, and the plain close button and its hover state. All source fixtures and boards are disposable.

Automated Linux Chromium checks do not establish macOS Safari behavior or native Mac trackpad support. Those still need manual testing on the target Mac.

Run the Office browser check with `/tmp/chalkboard-browser-venv/bin/python tests/browser_office.py`. It uses the bundled Word and Excel documents to check inline rendering, mouse and keyboard sheet switching, collapsing and reopening the workbook, and source-file integrity.
