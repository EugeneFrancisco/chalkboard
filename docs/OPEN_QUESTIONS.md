# Open questions, interpretations, and future work

## Working interpretations

These interpretations make the supplied brief usable without hiding inconsistencies. They remain reviewable.

| Topic | Interpretation used in the docs | Reason |
| --- | --- | --- |
| Click versus focus | Single click selects in board focus; double click edits | The detailed node interaction rules explicitly distinguish selection and focus |
| Resize names | Lock Scale on means resize viewport; off means scale content | The explicit toggle explanation is clear, while “scaled nodes”/“resize nodes” are used inconsistently |
| `.chalkboard` file/folder | One directory containing multiple boards | The installation and storage descriptions repeatedly specify a folder |
| External “upload” | Add a reference to an explicitly selected external source | Source contents must never be copied into the bundle |
| Infinite lattice size | Describe viewport/snapshot bounds and units rather than a total point count | An infinite canvas has no finite total lattice count |
| Pre-collapse restoration | Preserve the last valid expanded presentation | Restoring the final sub-threshold rectangle would immediately conflict with auto-collapse; exact capture timing remains open |

## Prototype decisions

[PROTOTYPE.md](PROTOTYPE.md) records the decisions implemented for version 0.1, including stack, storage, CLI lifecycle, coordinates, flat groups, and snapshots. The table below remains a checklist for the complete product; some items now have an initial implementation while others remain deferred.

## Full-product decision checklist

| Area | Decision needed |
| --- | --- |
| Stack and packaging | CLI/server/frontend technologies, installation, and global CLI versus locally bundled assets |
| Storage | JSON metadata schema, board-state format, revisions, migrations, atomic commits, flush cadence |
| Lifecycle | Initial/default board, repeated init, naming rules, opening a browser, server reuse and shutdown |
| Coordinate contract | Position anchor, base pixels per lattice unit, initial viewport scale, numeric constraints |
| Input | Linux shortcuts, mouse-only navigation, selection modifiers, boundary inclusion, empty-canvas click behavior |
| Focus/history | Undo routing and persistence across focus transitions, gesture coalescing, text/shape editor history, redo shortcuts |
| Groups | Ungrouping, nesting, marquee behavior when only some members are enclosed, membership after removal |
| Resize | Default Lock Scale state, edge handles, minimums, mixed constraints, and collapse during group transforms |
| Capability exceptions | Menu behavior for universal Lock Scale on proportional-only images and collapsed folders; collapse on already collapsed nodes |
| Collapse | Common dimensions, resizable collapsed cases, restoration capture point, supported image auto-collapse behavior |
| Context menus | Mixed Lock Scale values, exact toggle labels, selection behavior when right-clicking outside an existing selection |
| Sources | Version tokens, final write concurrency protection, watcher scope/fallbacks, cross-volume moves, relinking, path/symlink handling |
| Failures | Persistence failure UI, source conflict window details, optimistic-state reconciliation, missing-source restoration |
| Word/Excel | Open source engine candidates, licenses/footprint, supported extensions/features, fidelity criteria, edit/save granularity |
| Node UI | Image format support, crop UI, folder window interactions, shape text fit/padding/limits and Enter behavior |
| Fonts/colors | Linux Helvetica strategy, monospaced/serif choices, Excalifont acquisition/distribution, exact palette |
| API | Board selectors, finalized commands/schemas, error codes, exit codes, batch semantics, stale board revisions |
| Snapshots | Bounds/framing, size, loading policy, revision consistency, structural fields |
| Agent docs | Supported agent environments and placement of installed harness documentation |
| Performance | Measurable input/refresh latency, memory, board size and source size budgets |
| Delivery | Milestones and feature order; the brief does not establish a minimal first release |

## Explicit future work

- TensorBoard, W&B, PyTorch, NumPy, text/code, graph, and video adapters; determine capabilities per type.
- Graph creation through a floating manual plot builder.
- Remote viewing: authenticated public access, transport, frontend-local optimistic interactions, lazy data loading, and sync/error behavior.
- Evaluate Stanford authentication versus a locally displayed login code for remote access. Neither is selected.

The example workflows in [AGENT_API.md](AGENT_API.md) motivate these integrations without defining their implementation.

## Recording decisions

When an open item is resolved, document the decision and rationale in its canonical domain document, then update this file and the overview as needed. Do not treat a proposed architecture or an illustrative API example as an already agreed implementation detail.

## Follow-up interaction decisions (2026-12-28)

The owner superseded universal proportional corner resizing: non-image nodes now resize freely by corner or edge; images retain their proportions. Text and shape tools use click/drag placement, contextual actions share one top toolbar, style channels and alignments are independent, and the picker currently stays within its workspace. See [INTERACTIONS.md](INTERACTIONS.md), [VISUAL_DESIGN.md](VISUAL_DESIGN.md), and [PROTOTYPE.md](PROTOTYPE.md) for current behavior.
