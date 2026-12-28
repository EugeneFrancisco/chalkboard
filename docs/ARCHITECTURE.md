# Runtime, storage, and file safety

## Required architecture properties

The product should be lightweight, broadly compatible, and quick to use, with initial support for macOS and Linux. A terminal-installed `chalkboard` program initializes a directory, starts a localhost viewer, and manages one or more named boards in that directory's single `.chalkboard/` folder.

| Command | Required intent |
| --- | --- |
| `chalkboard init` | Initialize the current directory's `.chalkboard/` bundle |
| `chalkboard ls` | List the named boards in this directory |
| `chalkboard new chalkboard-name` | Create and open a named board |
| `chalkboard view chalkboard-name` | Open an existing named board |

The initial/default board, repeated initialization behavior, server lifecycle, browser launching, and unnamed command behavior require decisions. The original reference to one `.chalkboard` “file” is interpreted as the consistently described directory.

## Proposed component boundaries

This is a starting architecture, not a selected stack:

1. A local CLI handles initialization, board lifecycle, and machine-readable commands.
2. A localhost service owns board commands, source resolution, persistence, filesystem observation, and editor writes.
3. A browser viewer handles immediate interaction, rendering, and optimistic state.
4. File-type adapters provide rendering/editing capabilities and fidelity constraints.
5. UI and agent clients share command validation and mutation semantics.

The source of truth for file content is the actual file. The source of truth for committed board presentation is persisted board state. Rendered and optimistic state can be temporarily ahead of either and must reconcile explicitly after failures.

## State model

Required concepts, with exact schemas and storage format still open:

| Entity | Information |
| --- | --- |
| Directory bundle | Program assets as appropriate, schema version, board inventory, source tracking |
| Board metadata | Board identity/name, creation date and time, general metadata, editable `description` defaulting to an empty string; stored as JSON |
| Board state | Nodes, positions, dimensions, presentation, board-owned content, group relationships, sufficient state to restore the committed layout |
| Node instance | Stable node ID, type, geometry, resize behavior, collapse state, prior expanded presentation, optional source reference |
| Source reference | Current path, stable application identity, available filesystem identity, loaded source version, availability |
| Viewport | Camera state; whether to persist it per board or per viewer remains open |

There can be many boards per directory and many nodes per source. A node ID must survive a source rename or move. A stable node ID does not by itself locate a moved source.

Do not store or copy referenced file contents inside `.chalkboard/`. Board-owned text/shapes and presentation-only image crop settings belong there. Any proposed journal must respect this boundary; durable recovery of unsaved document content is not currently specified.

## Persistence and responsiveness

Render board interactions immediately in the frontend. Persist them asynchronously with acknowledgments, so dragging and resizing do not wait on disk or a future remote connection. Recover the last successfully committed layout after a crash. Pending changes must never be reported as durably committed before persistence succeeds.

**Proposed approach:** use a single command service, board revisions, and atomic state replacement or transactional storage. Define command coalescing and batch boundaries so a completed layout transaction can be recovered as a whole. Storage engine, flush frequency, and durable history policy are open.

For file editors, optimistically display edits and translate them into safe file writes over time. The exact debounce and commit policy should balance latency, fidelity, and corruption risk. Save failures and version conflicts must reconcile optimistic state rather than silently replacing newer source content.

## Safe source edits

Required behavior:

- Before each committed file write, verify that the source has not changed externally since the editor's loaded version. Overwrite only from an up-to-date state.
- Prefer atomic source writes where feasible.
- If a stale edit is detected, show a window explaining that the file changed and the chalkboard editor must reload from the source. Do not offer silent overwrite as a normal outcome.
- External edits should appear quickly in every node rendering that source.
- Read-only adapters need refresh behavior without the overhead of source write handling.

**Proposed write sequence:** retain a loaded version token; prepare edited output; revalidate the source before replacement; write a temporary sibling and atomically replace when supported; update the version and notify all node instances. Temporary write files must not be stored as node data in `.chalkboard/` and must be cleaned up appropriately.

Filesystem replacement alone does not provide cross-process compare-and-swap. The final strategy must address the interval between checking a version and replacing the file, available platform locking, source permissions/metadata, and applications that ignore locks. Do not claim complete concurrent-write protection merely because rename is atomic. Version tokens, locking, and conflict handling require a concrete design before writable adapters ship.

Document engines must preserve unsupported content or refuse unsafe writes. Rendering a file successfully is not proof that it can safely round-trip through an editor.

## Source changes and identity

Monitor filesystem events for edits, renames, moves, and deletions. Paths alone are insufficient identity. **Proposed approach:** combine application source IDs, filesystem identity where available, directory event correlation, and reconciliation when events are lost. Account for atomic replacement by external editors, which may change filesystem identity at the same path.

A missing source leaves a persistent node showing `{Filename} can’t be found.` in a light gray square. A rename or move should preserve node identity when tracking can resolve it. Tracking outside watched roots, cross-volume moves, ambiguous replacement, and manual relinking remain open.

Explicitly added external files remain references. “Upload” in the initial brief is interpreted as adding such a reference, because the data-copying prohibition applies equally to external files.

## Future remote viewing

Remote viewing is a TODO. The intended experience is an authenticated public endpoint representing a board on a remote machine. Stanford authentication and a locally displayed login code are alternatives to evaluate, not selected requirements.

Keep board interactions local to the frontend and synchronize to the backend asynchronously. Fetch additional source data lazily; newly revealed regions may be blank until loaded. A raw tunnel alone is unlikely to supply the desired experience. Authentication, transport, deployment, collaboration, and security details need a separate design.
