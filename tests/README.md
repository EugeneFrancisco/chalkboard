# Tests

Run the dependency-free service, persistence, and CLI checks from the repository root:

```sh
python3 -m unittest discover -s tests -v
```

GitHub Actions uses `python scripts/run_tests.py` to run the same discovery suite and publish failing test tracebacks as check annotations and in the job summary. This makes failures readable without downloading the full runner logs.

`browser_smoke.py` is an optional real Chromium acceptance check. It creates an isolated temporary directory, source fixtures, board, and localhost server on an ephemeral port; it never edits an existing user board. It begins by opening the login link from a different site to verify cookie/redirect behavior. It covers text editing and formatting, pointer dragging, full-enclosure marquee selection, shapes, grouping and anchored resizing, context menus, undo/redo, viewport transforms, the server filesystem picker, read-only previews, source changes/deletion, image crop presentation, metadata, polling, stale-mutation rejection, and reload persistence. It also rejects uncaught browser exceptions.

Install browser tooling in a separate development environment, then run:

```sh
python3 -m venv /tmp/chalkboard-browser-venv
/tmp/chalkboard-browser-venv/bin/python -m pip install playwright
/tmp/chalkboard-browser-venv/bin/python -m playwright install chromium
/tmp/chalkboard-browser-venv/bin/python tests/browser_smoke.py
```

Add `--headed` when a desktop display is available, or `--screenshot /tmp/chalkboard-smoke.png` to keep a final screenshot. Playwright and Chromium are test tools only; the Chalkboard runtime has no dependency on them. The optional browser script is excluded from normal `unittest` discovery.

Automated Linux Chromium checks do not establish macOS Safari behavior or native Mac trackpad support. Those still need manual testing on the target Mac.
