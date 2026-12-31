# Open questions, interpretations, and future work

## Working interpretations

These interpretations make the supplied brief usable without hiding inconsistencies. They remain reviewable.

| Topic | Interpretation used in the docs | Reason |
| --- | --- | --- |
| Click versus focus | Single click selects in board focus; double click edits | The detailed node interaction rules explicitly distinguish selection and focus |
| `.chalkboard` file/folder | One directory containing multiple boards | The installation and storage descriptions repeatedly specify a folder |
| External “upload” | Add a reference to an explicitly selected external source | Source contents must never be copied into the bundle |
| Infinite lattice size | Describe viewport/snapshot bounds and units rather than a total point count | An infinite canvas has no finite total lattice count |
| Pre-collapse restoration | Preserve the last valid expanded presentation | Restoring the final sub-threshold rectangle would immediately conflict with auto-collapse; exact capture timing remains open |

## Release planning

Start with the [first packaged release checklist](UPDATES.md#first-packaged-release-checklist). Remaining release work includes selecting distribution, making development and release installs safe to use together, validating clean installs and upgrades, and documenting recovery. The broader product questions below can be scheduled independently.

[PROTOTYPE.md](PROTOTYPE.md) describes what works today. [UPDATES.md](UPDATES.md) records the update strategy, including automatic guide refresh, local Git ignores, version 1 to 2 migration with backups, workspace-relative paths and recognition of newly supported file cards.

## Full-product decision checklist

| Area | Decision needed |
| --- | --- |
| Distribution | Choose a package manager, release cadence and version policy for the installed CLI, server and web assets |
| Storage | Future schema upgrade paths, backup retention and recovery, history size on large boards |
| Lifecycle | Detect stale background servers after an upgrade and decide how to isolate development workspaces |
| Coordinate contract | Position anchor, base pixels per lattice unit, initial viewport scale, numeric constraints |
| Input | Linux shortcuts, mouse-only navigation, selection modifiers, boundary inclusion, empty-canvas click behavior |
| Focus/history | Undo routing and persistence across focus transitions, gesture coalescing, text/shape editor history, redo shortcuts |
| Groups | Ungrouping, nesting, marquee behavior when only some members are enclosed, membership after removal |
| Resize | Minimum viewport dimensions and collapse during group transforms |
| Collapse | Common dimensions, resizable collapsed cases, restoration capture point, supported image auto-collapse behavior |
| Context menus | Selection behavior when right-clicking outside an existing selection |
| Sources | Stronger concurrent write protection, watcher scope, tracking individual renames and cross-volume moves, manual relinking |
| Failures | Persistence failure UI, source conflict window details, optimistic-state reconciliation, missing-source restoration |
| Word/Excel | Open source engine candidates, licenses/footprint, supported extensions/features, fidelity criteria, edit/save granularity |
| Node UI | Image format support, crop UI, folder window interactions, minimum readable shape label size and overflow in very small shapes |
| Fonts/colors | Excalifont acquisition/distribution if a handwriting option is needed. See [visual design](VISUAL_DESIGN.md) for current fonts and palette. |
| API | Compatibility and schema evolution for the [current interface](../chalkboard/AGENTS.md) |
| Snapshots | Additional formats, dimensions, loading policy, revision consistency, and whether to expose viewer bounds, zoom, selection, and focus |
| Agent integrations | [User-level setup](ARCHITECTURE.md#user-level-agent-setup) supports Codex and Claude Code. Decide which additional agents and integration protocols to support and validate their guide discovery. |
| Performance | Measurable input/refresh latency, memory, board size and source size budgets |
| Delivery | Milestones and feature order; the brief does not establish a minimal first release |

## Explicit future work

- Consider multi-run overlays, following new event shards and non-scalar dashboards beyond the [local training charts](PROTOTYPE.md#training-logs).
- Add PyTorch and NumPy adapters. Define preview, editing and agent operations per type. File recognition alone does not render an array.
- Extend the existing text/code previews if a general code editor is needed. Markdown already supports source edits. Graph creation and editing, CSV links and video playback are implemented.
- Decide whether to support portable board export/import for Git-based sharing. Keep personal history, absolute machine paths and credentials out of any exchange format.
- Design durable remote access and permission levels. Current [temporary previews](REMOTE_PREVIEWS.md#access-boundaries) allow board edits and eligible Markdown writes. Read-only links, per-user roles and permanent hosting remain open.

Example workflows include arranging Word and Excel files by client, placing checkpoints and videos above evaluation plots, and collecting TensorBoard runs alongside training curves.

## Recording decisions

When an open item is resolved, document the decision and rationale in its canonical domain document, then update this file and the overview as needed. Do not treat a proposed architecture or an illustrative API example as an already agreed implementation detail.

## Follow-up interaction decisions (2026-12-28)

The owner superseded universal proportional corner resizing: images and videos retain their proportions while other nodes resize freely by corner or edge. Text and shape tools use click/drag placement, contextual actions share one top toolbar, style channels and alignments are independent, and the picker currently stays within its workspace. See [INTERACTIONS.md](INTERACTIONS.md), [VISUAL_DESIGN.md](VISUAL_DESIGN.md), and [PROTOTYPE.md](PROTOTYPE.md) for current behavior.
