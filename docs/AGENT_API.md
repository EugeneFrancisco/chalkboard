# Agent harness and command interface

## Contract and scope

Human UI actions and agent commands should call the same first class server operations. Agents must be able to discover boards and displayed files, inspect node geometry and state, manipulate layout, add board-owned content, and obtain visual and structural snapshots.

The examples below are requirements and illustrative interface sketches, not an implemented CLI or a finalized schema. Exact command naming beyond supplied examples, selectors, errors, and batch semantics remain open.

## Board lifecycle and metadata

Support `chalkboard init`, `chalkboard ls`, `chalkboard new NAME`, and `chalkboard view NAME` as described in [ARCHITECTURE.md](ARCHITECTURE.md).

Creating a board must create JSON metadata including creation date/time, general metadata, and `description: ""`. Provide an API operation to read and update the description. Descriptions help agents find boards later; define how board listing exposes them. Metadata editing must not require direct state-file editing.

## Required command capabilities

| Capability | Required result |
| --- | --- |
| List nodes | Node IDs, types, source references where relevant, positions, dimensions, and presentation state |
| Add file-node | Add a reference to a selected file and return its new node ID |
| Add text/shape | Create board-owned content at specified coordinates and return IDs |
| Move and resize | Apply the same validated transforms as viewer interactions |
| Other board mutations | Expose the relevant first class board actions, including presentation changes |
| Structural snapshot | Return a coherent board state with all node IDs, geometry, and states, without generating an image |
| Image snapshot | Render a board image for visual reasoning |
| Batch operations | Submit several operations with structured results |
| Describe board | Read/update metadata description |

Return IDs and well-defined machine-readable errors. Agents must not need to parse prose to determine success or identify affected nodes. Define a board selector for every command so multiple named boards cannot cause accidental edits to a different board.

## Supplied examples

```sh
chalkboard nodes list --json

chalkboard nodes add \
  --file reports/2026.xlsx \
  --x 100 --y 200

chalkboard nodes move \
  --id node_123 --x 400 --y 200

chalkboard nodes resize \
  --id node_123 --width 500 --height 300

chalkboard snapshot \
  --output board.png
```

Coordinates and dimensions are world lattice units. The values above are examples, not pixels or recommended default sizes. The omitted board selector and geometry anchor convention must be specified before implementation.

## Coordinate and snapshot information

Agents need an explicit coordinate description: positive x right, positive y down, one unit per lattice spacing, positions and dimensions independent of camera zoom. An infinite board has no finite total lattice-point count. Expose the visible world bounds, zoom, lattice spacing, and snapshot bounds so the request to explain “how many lattice points” translates into a useful finite region rather than a false board size.

Structural snapshots should include enough information to distinguish selected from focused nodes and collapsed from expanded nodes, along with source availability, grouping, and node types. The final schema should define coordinate anchors, revisions, units, and what board-owned content is included.

Image snapshots require defined framing: current viewport, explicit bounds, or fit-to-content; output dimensions and loading completion policy are open. Avoid capturing inconsistent portions of a changing layout without indicating the captured revision.

## Proposed response and batch design

Use a versioned JSON success/error envelope, explicit exit codes, and stable error codes. Candidate error categories include unknown board/node, missing source, unsupported action, invalid geometry, stale board revision, stale source version, and persistence failure. These are proposed categories, not finalized identifiers.

Consider expected board revisions to detect agents editing stale structural snapshots. Keep this separate from mandatory source-version checks for file writes. Batch design must define ordering, dependent creation references, atomicity, and partial failures. Do not imply that a board transaction can roll back arbitrary source-file writes without an explicit design.

## Agent-facing documentation

The client guide is maintained in [chalkboard/AGENTS.md](../chalkboard/AGENTS.md) and installed directly at `.chalkboard/AGENTS.md` by `chalkboard init`. Re-running initialization refreshes it from the installed package. It documents the implemented client interface, discovery, coordinates, source-versus-node semantics, commands, snapshots, and errors. Keep it current with client-visible API changes. This repository's root `AGENTS.md` guides development agents. Specific agent environments and integration protocols remain open.

## Example user workflows

- Find relevant Excel files and arrange them on the left; arrange a client's Word documents on the right of the same board.
- Plot evaluation histograms and place each run's checkpoint and videos above its plot.
- Build a board of current evaluation TensorBoards and training-run plots.
- Put a revenue graph at the center and investor reports on the right, ordered by year.

These illustrate composition and discovery goals, including future adapters. Agents still inspect and analyze source files directly when needed; the board adds a spatial human/agent interface to the directory.

## Implemented style and stacking updates

Node updates accept independent `font_color`, `border_color`, and `fill` fields; border/fill also accept `transparent`. `horizontal_align` accepts `left`, `center`, or `right`, while `vertical_align` accepts `top`, `middle`, or `bottom` on text/shape nodes. Legacy `color` sets font and border together when the separate fields are omitted. Non-image dimensions can be changed independently; image resizes preserve proportions.

Persisted node-array order is back-to-front. Use the shared command `{ "op": "reorder", "ids": ["node_123"], "direction": "up" }` or the CLI `chalkboard nodes reorder --board NAME --id node_123 --direction up`. Directions are `up`, `down`, `front`, and `back`; a selection retains its internal order and the change supports board undo/redo.

## Stable IDs for immediate viewer feedback

`add` can include a client-generated `node.id` of the form `node_` followed by 32 lowercase hexadecimal characters; omission retains server-generated IDs. IDs are unique within a board, immutable after creation, and duplicates fail with `NODE_EXISTS`. Clients can therefore queue a move, edit, or removal using the same ID before its addition is acknowledged. Batches remain atomic and can refer to explicitly supplied earlier IDs.

Authenticated `GET /api/file-preview?path=...` serves read-only image/text previews within the current workspace before a file-node is committed. It applies the same size limits and regular-file checks as node previews, rejects paths or symlinks escaping the workspace, and refuses application control folders. It creates no node or file copy.
