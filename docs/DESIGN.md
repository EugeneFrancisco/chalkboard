# Chalkboard design

## Status and purpose

This is the organized product specification supplied by the project owner. It describes intended behavior, not an existing implementation. Explicitly marked **proposals** are implementation recommendations; **open decisions** are collected in [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md). The broader design leaves later components open. A first implementation now exists: see [PROTOTYPE.md](PROTOTYPE.md) for its Python/browser stack, storage decisions, scope, and limits.

Chalkboard adds a local, infinite whiteboard interface to a directory. Users choose files to display, arrange their nodes spatially, and edit supported files through those nodes. Board-owned text and shapes add context around the files.

## Development repository versus installed chalkboard

The installation supplies the CLI, server, agent guide and web assets. Each `<user-directory>/.chalkboard/` holds local board state, history, metadata and runtime records. File nodes reference underlying files without importing their contents. Update the application once, then maintain each workspace as it opens. See [Updates and releases](UPDATES.md) before changing compatibility or packaging.

There is one `.chalkboard/` directory per initialized directory, potentially containing multiple named chalkboards. Each board has its own layout and metadata. Closing and reopening a session preserves committed progress.

## Vocabulary

| Term | Meaning |
| --- | --- |
| File | The actual source file or folder on the host computer |
| File reference | A stable source ID and path shared across instances. Workspace targets use relative storage and external targets keep absolute paths. |
| Node | A positioned object on a board with presentation state |
| File-node | A node referring to a source file or folder; several nodes may refer to the same source |
| Chalkboard-node | Board-owned content, such as a text label or shape, without a user-directory source file |
| Board operation | A change to board presentation or board-owned content that does not edit a source file |
| File operation | A supported editor action that changes an underlying source file |
| Board focus | Board commands and board undo own keyboard input |
| Node focus / edit mode | An active node editor owns input and its editor undo |
| Selection mode | Selected nodes can be manipulated as board objects while board focus remains active |
| World unit | One lattice spacing in the board's fixed coordinate system |

## Core requirements

- Present an infinite plain white canvas with fixed world coordinates and no visible grid or origin marker. The initial viewport centers on `(0, 0)`, with positive x right and positive y down.
- Keep node world positions and dimensions independent of viewport zoom and pan.
- Show only files the user chooses to add. Support files from the directory, its subdirectories, and explicitly chosen external locations.
- Allow multiple instances of a source file, with independent placement and presentation.
- Keep board operations separate from file operations, including keyboard ownership and undo behavior.
- Provide selection, dragging, resizing, grouping, collapse/expand, and context menus with clear eligibility counts.
- Support local viewing through a localhost server, initially on macOS and Linux.
- Make UI updates responsive and optimistic while safely persisting changes.
- Detect external file changes and missing files; never silently overwrite a newer source version.
- Expose first class operations to both the viewer and agent tools, including structured state and image snapshots.
- Keep the interface clean. Add labels only when they help the user understand or act.

## Reading paginated documents

Give PDFs, slide decks and other paginated documents two consistent ways to read. Start with a single page or slide and offer continuous vertical scrolling from the context menu. Keep the same compact navigation header in both views, carry the visible page across a switch and size the default window to fit one standard page without scrollbars. Follow the [shared document controls](VISUAL_DESIGN.md#paginated-documents) for sizing, navigation and history.

## Initial feature scope

| Area | Intended scope |
| --- | --- |
| Board | Infinite canvas, selection, grouping, transforms, board undo/redo, persistence |
| Files | Picker, drag and drop, source references, external changes and missing-file handling |
| Document nodes | Read-only PDF pages and PowerPoint slides, Word rendering and basic text/font edits; Excel rendering, sheet tabs, and basic editing |
| Media and organization | Images with presentation-only crops; folders with floating contents windows |
| Board-owned content | Text and square, circle, and diamond shapes with editable text |
| Unknown file types | Collapsed filename/icon nodes with no expand action |
| CLI and agents | Initialization, named boards, metadata, node operations, batches, snapshots, structured results |
| Additional prototype features | [NumPy arrays](NODE_TYPES.md#numpy-arrays), TensorBoard and W&B scalar charts, graphs, video playback, text/code previews, Markdown editing and temporary authenticated remote previews |
| Deferred | PyTorch, general code editing and persistent remote deployment |

The product should support many file types eventually. The initial feature list is a product target, not a claim that all features should be delivered in one milestone. Implementation sequencing remains open.

## Document map and ownership

| Document | Canonical subject |
| --- | --- |
| [REMOTE_PREVIEWS.md](REMOTE_PREVIEWS.md) | Reusable Cloudflare development previews and access rules |
| [PROTOTYPE.md](PROTOTYPE.md) | Current implementation, decisions, and limitations |
| [UPDATES.md](UPDATES.md) | Application updates, workspace upgrades, compatibility rules and the first packaged release checklist |
| [INTERACTIONS.md](INTERACTIONS.md) | Focus, selection, gestures, transforms, collapse, undo |
| [NODE_TYPES.md](NODE_TYPES.md) | Type-specific rendering and editing contracts |
| [VISUAL_DESIGN.md](VISUAL_DESIGN.md) | Canvas appearance, toolbar, typography, colors |
| [ARCHITECTURE.md](ARCHITECTURE.md) | CLI lifecycle, packaging, persistence, source safety, performance |
| [Client guide](../chalkboard/AGENTS.md) | Supported CLI and HTTP operations |
| [TESTING.md](TESTING.md) | Test strategy and acceptance scenarios |
| [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md) | Ambiguities, decisions to make, future work |

Use the relevant domain document as the authority for its detailed behavior. Keep this overview short when features evolve.
