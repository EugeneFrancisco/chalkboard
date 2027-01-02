# Runtime, storage, and file safety

## Required architecture properties

The product should be lightweight, broadly compatible, and quick to use, with initial support for macOS and Linux. A terminal-installed `chalkboard` program initializes a directory, starts a localhost viewer, and manages one or more named boards in that directory's single `.chalkboard/` folder.

See the [client guide](../chalkboard/AGENTS.md#find-a-board-or-create-one) for initialization and named board commands. Follow [Updates and releases](UPDATES.md) for the installation boundary, workspace upgrades and compatibility tests.

## User-level agent setup

[`chalkboard setup`](../README.md#agent-commands) runs independently of workspace storage. It copies the packaged [skill](../chalkboard/SKILL.md) to the current user's skill directories. To support another agent with the same skill format, add its display name, home-relative skills directory and invocation to `AGENTS` in [skills.py](../chalkboard/skills.py). The skill runs `chalkboard guide` to load the [client guide](../chalkboard/AGENTS.md) directly from the package. This selects instructions for the executable on PATH, even after an upgrade changes the installation path. Workspace discovery and all API details live in the guide. Initialization and viewer launch leave any legacy instruction files alone.

The management comment in `SKILL.md` identifies copies eligible for replacement. Preserve it across releases. Setup skips identical files, rejects unmarked files and symlinks, and handles each destination independently. `chalkboard setup --json` returns per-agent results in `data.integrations` on success. If any destination fails, it exits with status 1 and includes all results in `error.integrations` with code `SETUP_FAILED`.

## Component boundaries

The [prototype](PROTOTYPE.md) uses Python, SQLite and a browser frontend. The intended responsibilities are as follows.

1. A local CLI handles initialization, board lifecycle, and machine-readable commands.
2. A localhost service owns board commands, source resolution, persistence, filesystem observation, and editor writes.
3. A browser viewer handles immediate interaction, rendering, and optimistic state.
4. File-type adapters provide rendering/editing capabilities and fidelity constraints.
5. UI and agent clients share command validation and mutation semantics.

The source of truth for file content is the actual file. The source of truth for committed board presentation is persisted board state. Rendered and optimistic state can be temporarily ahead of either and must reconcile explicitly after failures.

## State model

The following concepts cover current behavior and longer-term requirements.

| Entity | Information |
| --- | --- |
| Workspace | Storage version, board inventory, source tracking and private runtime records |
| Board metadata | Board identity/name, timestamps and editable `description` defaulting to an empty string. SQLite is authoritative. JSON exports are derived. |
| Board state | Nodes, positions, dimensions, presentation, board-owned content, group relationships, sufficient state to restore the committed layout |
| Node instance | Stable node ID, type, geometry, resize behavior, collapse state, prior expanded presentation, optional source reference |
| Source reference | Current path, stable application identity, available filesystem identity, loaded source version, availability |
| Viewport | Camera state; whether to persist it per board or per viewer remains open |

There can be many boards per directory and many nodes per source. A node ID must survive a source rename or move. A stable node ID does not by itself locate a moved source.

Do not store or copy referenced file contents inside `.chalkboard/`. Board-owned text/shapes and presentation-only image crop settings belong there. Any proposed journal must respect this boundary; durable recovery of unsaved document content is not currently specified.

## Persistence and responsiveness

Render board interactions immediately in the frontend. Persist them asynchronously with acknowledgments, so dragging and resizing do not wait on disk or a future remote connection. Recover the last successfully committed layout after a crash. Pending changes must never be reported as durably committed before persistence succeeds.

The prototype uses a shared command path, board revisions and one SQLite transaction per command or batch. It retains up to 100 undo/redo states. Future changes to history size or representation must preserve atomic recovery and account for old history during upgrades.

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

The source registry maps each stable source ID to its current path across boards and history. Workspace references record device, inode, file type and creation time where available. On filesystems without creation times, a matching modification time helps guard against inode reuse. Only metadata is stored. Previous paths validate references copied before a move.

A verified move can reuse a path registered on another board or in history. The moving source becomes the preferred ID for new nodes at that path. The previous occupant keeps its ID, last known location, and identity for independent recovery. Both changes commit together, so a pair of files can swap paths even if their boards open at different times.

On macOS, Chalkboard also saves [Core Foundation file bookmarks](https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/FileSystemProgrammingGuide/AccessingFilesandDirectories/AccessingFilesandDirectories.html) for workspace sources. When a file or folder moves, the server asks macOS for its current location without mounting volumes or prompting the user. It accepts only canonical workspace paths of the expected type, rechecks the destination under the write lock and renews the bookmark after a move or replacement. Bookmarks stay in the workspace database and are never sent to the browser.

Board reads check the saved locations. Unresolved identities share one workspace search outside the layout write transaction. The search skips symlinks, excluded directories and ambiguous hard links. On a match the server verifies the location again under a write lock. Otherwise a regular replacement at the original path can establish a new identity. The viewer retries failed searches with increasing delays of up to 30 seconds and checks the saved path on every poll. Existing previews remain mounted for at least three seconds after a failed lookup, until a later poll confirms the loss.

A missing source leaves a persistent node showing `{Filename} can’t be found.` in a light gray square. A rename or move should preserve node identity when tracking can resolve it. Tracking outside watched roots, cross-volume moves, ambiguous replacement, and manual relinking remain open.

Explicitly added external files remain references. “Upload” in the initial brief is interpreted as adding such a reference, because the data-copying prohibition applies equally to external files.

## Remote viewing

Temporary authenticated [remote previews](REMOTE_PREVIEWS.md) are available. Persistent deployment, identity and permission models remain open. Stanford authentication and a locally displayed login code are options to evaluate.

Keep board interactions local to the frontend and synchronize to the backend asynchronously. Fetch additional source data lazily; newly revealed regions may be blank until loaded. A raw tunnel alone is unlikely to supply the desired experience. Authentication, transport, deployment, collaboration, and security details need a separate design.
