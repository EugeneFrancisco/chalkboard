# Testing strategy and acceptance criteria

## Status and responsibilities

This is the intended test plan, not a record of executed tests. See [the test guide](../tests/README.md) for executable checks. Manual runs and agent harness tabs share source-only templates in `tests/fixtures/`. Use `python3 tests/workspace.py` to list them and `python3 tests/workspace.py demo --tunnel` for a fresh remote test. Coding and testing agents should use the domain specifications to define expected behavior, and consult [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md) rather than inventing expected behavior for unresolved cases.

Keep test code and fixtures separate from shipped product code and `.chalkboard/` bundles. Use isolated fake directories. Most board-state and command tests can use in-memory fake filesystem records; actual temporary files are necessary for atomic writes, filesystem events, renames, and document fidelity. Never use a developer's real files as writable fixtures.

## Test layers

| Layer | Main purpose |
| --- | --- |
| Model/unit | Geometry, selection, groups, capability eligibility, focus routing, command validation |
| Persistence/service | Board revisions, commit recovery, metadata, source identity, conflicts, shared references |
| CLI/API integration | Shared command behavior, JSON results, errors, batch rules, board targeting |
| Viewer interaction | Mouse/trackpad gestures, selection versus editing, toolbar/context menus, text controls |
| Adapter/fidelity | Accurate rendering, supported edits, preservation of unrelated source features |
| Platform/performance | macOS/Linux filesystem and input behavior, dependency/font availability, responsiveness |

Avoid tests that merely repeat implementation details. Assert user-visible behavior and integrity properties.

## Board geometry and input

- Initial camera centers at the origin, x increases right, and y increases down. Pan/zoom leave world node geometry unchanged.
- A marquee includes fully enclosed nodes and excludes partial overlap. Cover negative coordinates and, after a decision, exact-boundary cases.
- Single click selects without editing; double click edits; Escape/outside click returns to board focus.
- Board and editor undo route correctly, including edits to board-owned text and shapes once history behavior is decided.
- Dragging selected nodes moves the intended selection; group member selection selects the entire group.
- Non-image corner resizing changes width and height independently and anchors the opposite corner; edge and full-border drags change only the relevant dimension. Group transforms move positions along with dimensions. Image-only resizing remains proportional, including images within mixed selections.
- Mixed selections resize non-image windows without changing their preferred text size. Images scale proportionally within their new bounds.
- Multi-selection menus show the union of actions, accurate eligible counts, and mutations only to eligible nodes.
- Board gestures leave no native browser text highlight; editable spans still allow normal text selection.
- Layer actions move selected nodes forward/backward without changing their relative order, persist across reload, and undo/redo correctly.
- Single-node context labels omit “all nodes”. Mixed selections show exact eligible counts for collapse and expansion, and apply only to that subset. More reliably toggles open/closed on repeated clicks.
- Enter on one selected text node or shape enters editing with text highlighted. Shape drawing shows the actual geometry during the pointer gesture and on release before save acknowledgment.
- Copy one node and a mixed selection by shortcut and context menu. Check group independence, shared sources, relative positions, layer order and one-step undo. After pan and zoom, check the copies center on the pointer for keyboard paste or the blank canvas right-click for menu paste. Editing text keeps native clipboard behavior.

## Collapse and special presentation

- Explicit collapse and expand preserve center and saved expanded presentation.
- `min(width, height) < 1` world unit auto-collapses eligible file-nodes; equality does not trigger the strict threshold. Camera zoom never triggers it.
- Resizing an automatically collapsed node never expands it implicitly.
- Moving a collapsed node then expanding restores the former presentation around the new center.
- Unsupported files remain collapsed, show filename/type, allow permitted resizing, and expose no expand action.
- Folder contents open in a floating window; folder nodes have no default expanded document view.
- The inline image crop controls on the board support initial drag selection, resizing/moving a crop, apply/cancel/reset, and undo/redo; crop presentation persists while source image bytes remain unchanged.

## Board-owned content

- Click to start a note and check that it grows horizontally while typing. Drag in either direction or resize a note to set fixed bounds. Check live wrapping, shrink-to-fit, re-editing, font changes, undo and reload. Pinch and use the zoom buttons while editing both notes and shapes, then keep typing at the same caret. Shift+Enter adds a line break and Enter returns to board focus.
- Text toolbar clicks arm a crosshair, a canvas click places text, and shape tools drag out bounds; Escape cancels placement. Typing while creation is waiting on network latency must not lose characters or trigger board shortcuts.
- Double-click text editing allows replacement/editing of the existing text without shifting its horizontal or vertical alignment.
- Shapes resize through their handles, keep their dimensions when text changes, wrap text, shrink overflowing text, and grow it again when space permits under the selected font-fit policy.
- Verify the shape icon tracks live resizing in both directions, including the 3:1 cap. Border patterns and thickness presets work on text and every shape, and corner options affect only rectangles. Check the preview, saved node, undo/redo and SVG snapshot.
- Compare striped and cardstock fills on each shape, with rounded corners, transparent edges, dotted and dashed borders. Check that a swatch changes style and color in one undo step and recoloring keeps the folds fixed. Move, zoom to 400% and reload to check sharpness and repeatability. Drag a resize handle and verify solid fill during the drag and one new texture after release. Undo to restore the previous sheet.
- Toggle bold and italic with Command/Ctrl+B and Command/Ctrl+I during typing and in board focus. Combine underline and strikethrough from the A menu. Verify caret retention, shape text fitting and persistence after delayed creation.
- Contextual controls stay within the same expanding main toolbar. Font, border, and fill colors are independent, and horizontal/vertical alignment round-trip through state. Text and shape edits persist as board state without creating source files in the user directory.
- Try the rainbow swatch on all three fill rows, border and font. Drag beyond the square and release. Check the dot clamps to the chosen edge, one undo restores the previous style, and the font picker preserves a typing caret. Verify the sliders with Tab and arrow keys.

## File references and source safety

- Adding nodes references sources without copying their contents into `.chalkboard/`.
- Multiple nodes may reference one file; presentation is independent and source edits update every instance.
- Moving/resizing/cropping/collapsing/removing nodes leaves source bytes intact. Removing the last node never deletes the file.
- CLI-added external files remain valid references. The Finder-style UI picker is scoped to the workspace and its subdirectories, with a fixed directory title, breadcrumb navigation, selectable folders/files, an SVG folder icon, PNG file icons, and one Add selected button. Escaping the workspace through paths or symlinks is rejected.
- Native vertical and horizontal scrolling, including scrollbar pointer dragging, changes preview scroll position while node geometry stays fixed. Dragging the body or header still moves the node; dragging the native scrollbar does not.
- External edits refresh visible nodes promptly under a defined target.
- Resolvable moves and renames preserve node identity. Deletion displays the required missing-file square and message.
- Move a PNG up one folder to a path used by a removed node on another board. Confirm it remains visible through polling and reload. Repeat while the viewer is stopped. Undo the earlier removal and verify that each source retains its ID.
- Atomic replacement by an external application is handled as a source update under the chosen identity policy.
- A stale editor may render optimistic changes, but its save must not silently overwrite a newer source. Verify the alert and reload/reconciliation behavior.
- Exercise changes before write preparation, during preparation, and near final replacement according to the concurrency strategy. Include concurrent nodes/editors referencing one source.
- Failed writes, permission failures, and interrupted saves preserve a valid source file and report the correct outcome. Check temporary-file cleanup and applicable file metadata.

## Find in the viewer

- Check whole-board, single-node and multiple-node scopes. Verify the first multi-node search leaves the camera and file views alone, outlines only matching nodes and lists each occurrence.
- Check literal matches across formatting boundaries and repeated hits in one node. Test Enter, Shift+Enter, card clicks, Ctrl/Command+F and Escape. Confirm the selected result remains visible beside the panel.
- Visit an offscreen PDF page, a slide, an Excel sheet, a collapsed preview and a Markdown draft. Verify the viewer restores the prior view and preserves the source, draft, selection and board history.

## NumPy nodes

- Open `.npy` scalars, vectors, matrices and higher-rank arrays in C and Fortran order, plus stored and compressed `.npz` archives. Compare axis swaps and fixed indices with NumPy slicing. Check the range hints, invalid input, empty arrays, five significant digits and row and column paging.
- Change the array and slice on one of two nodes referencing the same file. Verify CLI and HTTP previews, undo, redo, collapse and reload. Verify paging and temporary preview overrides leave the board revision unchanged. Check source bytes and confirm snapshots store only presentation and source references.
- Try a missing key after source replacement. Reset the slice and check recovery. Reject malformed, oversized and object arrays without evaluating pickled data.

## Document fidelity

Use independently prepared Word/Excel fixtures covering simple supported edits and features the editor does not support. Edit a targeted value/text/style and verify that unrelated structures survive reopening in an independent reader or application. Include Excel sheet switching and multi-sheet workbooks.

Adapters that cannot preserve a fixture must refuse unsafe writes or expose a deliberately limited capability. Choose the exact supported feature matrix before making a compatibility claim. Test read-only adapters without unnecessary write machinery.

## Folder-to-board pointer drags

Both toolbar-opened and folder-node-opened picker windows share the drag behavior. Assert the pointer threshold, rapid fade/dismissal, visible rendered node following the pointer before drop, exact drop coordinates, and restoration of the same folder window afterward. Images use actual preview content when available; every type has a frame immediately. Cancelling a drag creates no node. Test files and folders at several depths. Each arrow click toggles children without selecting the folder or changing breadcrumbs. Double-clicking the arrow toggles twice. Clicking the rest of the row selects the folder without toggling. A native double-click there enters the folder. Check that a drag preserves expansion and scroll position and that Add selected includes nested selections. Verify that folder icons remain sharp at maximum zoom.

## Lifecycle, recovery, and agent parity

- With a disposable home, run the installed `chalkboard setup` twice outside the checkout. Confirm both skills match the packaged file, reruns preserve unchanged files and the project stays empty. Check a managed update, a conflicting custom skill, symlinks, partial success and refusal under sudo.
- Try the [example prompts](../README.md#agent-commands) in both agents. Before initialization, expect guidance to run `chalkboard init`. After initialization, invoke from a subdirectory and verify the agent reads the full `chalkboard guide` output and lists the correct boards. Repeat in another project without running setup again.
- In a disposable Git repository, run `init` twice and launch `view`. Confirm no guide files are generated, existing ignore rules and instructions survive, and default local state stays out of Git. Switch installations on PATH and check that `chalkboard guide` follows the new package without running setup or touching a workspace. Check that board revisions, layout and history survive maintenance.
- Follow the [upgrade checklist](UPDATES.md#first-packaged-release-checklist). Test a prior workspace in its original location, then move the whole project. Check internal, external and missing references, source IDs, undo/redo, backup readability and interruption recovery.
- Introduce support for a formerly unsupported file in a test. Confirm the same card becomes expandable through the CLI and viewer without a layout change. Expand it, undo and redo.
- Named boards list/open correctly and keep layouts and descriptions isolated within one `.chalkboard/` directory.
- New board metadata is valid JSON with creation date/time and a blank description. API updates survive reopening.
- Session reopen restores committed state. Inject failures around commit boundaries to confirm recovery to the last successful layout rather than a partial transaction.
- UI and agent commands perform equivalent validated board operations. Clients can identify affected nodes and handle revision conflicts from structured results.
- CLI success returns IDs; failure returns stable structured errors and correct exit codes under the chosen contract.
- Structural snapshots include all expected IDs/geometry/state with coordinate metadata. Visual snapshots respect the chosen framing and capture rules.
- Batches obey their documented ordering, atomicity, and failure policy. Explicit board selectors prevent cross-board edits.

## Performance and platform checks

Measure frontend response independently of backend commit time. Inject at least 750 ms delay into node creation and deletion requests and verify the local node frame or removal before the response. Queued edits must retain their stable ID, and rejected commands must reconcile without discarding acknowledged changes. Simulated slow storage or remote data loading must not block basic board dragging, resizing, pan, or zoom. Test remote preview reconciliation with injected network delay and cover blank-region loading when available.

Define representative board sizes, source sizes, refresh latency, input latency, and memory budgets before claiming performance targets. Use automated platform checks where feasible and manual macOS trackpad/native picker validation with the owner. Development on Linux must remain supported.

## Reporting

Record what was tested, environment, fixture types, results, and untested limits. Label deferred adapter and remote tests as future coverage. Do not report a written test plan as executed validation.

## Training log nodes

- Use the disposable [humanoid replay](../tests/README.md#replay-training-logs). Verify both formats against the underlying CSV measurements. Partial records must not duplicate points, flash an error or create board revisions. Cover missing and replaced files, corrupt checksums, large logs, sampling, multiple instances and concurrent reads.
- Exercise tag filtering, overlays, color, smoothing, linear and logarithmic axes, timestamps, nearest-point readouts, zoom at different camera scales, reset, undo and reload. Check that dragging moves the node outside chart zoom mode. Source bytes must stay intact.
- Compare the CLI summary and single-tag samples with authenticated HTTP previews. Test saved generic cards, batch rollback, copy/paste, revision guards and the installed guide examples. Verify that snapshots and history contain only references and settings.
