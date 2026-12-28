# Board and node interactions

## Focus and selection

The later, detailed click rules in the original specification govern: a single click selects a node; a double click enters its editor. The opening description loosely associated any click with node focus. That discrepancy is recorded in [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md).

| Input or state | Required behavior |
| --- | --- |
| Single click on a node | Select it; remain in board focus |
| Double click on an editable node | Enter node focus / edit mode |
| Enter with one shape selected | Enter its editor, selecting existing text or placing an empty cursor |
| Escape from node focus | Return keyboard ownership to the board |
| Click outside an active editor | Return to board focus |
| Command+Z in board focus | Undo a board operation |
| Command+Z in node focus | Route undo to the active editor |
| Right click on a node | Select the target and open its context menu; preserve a relevant multi-selection when the target is already selected |

Selection alone never makes typing edit source content. Collapsed nodes have no editable content until expanded. Text and shape editing is a board operation even though it occurs in node focus: focus determines input ownership, while operation type determines what is persisted. The exact history behavior across focus transitions is still open.

## Board gestures

In board focus, dragging on empty canvas draws a selection rectangle. Include a node if and only if its entire bounds are enclosed. Partial overlap is insufficient. Boundary inclusivity and group interactions need a precise implementation decision.

Board dragging and selection must not select browser text or leave blue selection ranges. Text selection is enabled only inside the active editor. Native document preview scrollbars and wheel scrolling operate inside the preview when it actually overflows in the gesture direction, without moving its node. When the preview fits and cannot scroll in that direction, two-finger scrolling pans the board instead. Pinch/Ctrl-wheel zoom continues to affect the board. Overflowing previews retain native scrolling at their scroll limits. Dragging the preview body or its header moves the node; distinguish actual scrollbar targets from body drags.

Two-finger trackpad movement pans; pinching zooms. Pan and zoom change the viewport transform, not node world coordinates. Selected nodes can be dragged to reposition them. Mouse-only pan controls, selection modifiers, and Linux shortcut equivalents remain open.

## Context menus and grouping

All nodes conceptually expose `Lock Scale`; file-nodes expose `Collapse Node` when applicable. Type-specific actions are listed in [NODE_TYPES.md](NODE_TYPES.md). Image and folder exceptions need a final menu policy.

For several selected nodes, present the union of available actions. Apply an action only to eligible selected nodes. Include the affected count: for example, `Collapse 3 of 5 Nodes` or `Lock Scale on all nodes`. For a single selected node, use the action name without “all nodes” or a redundant count. For multiple selections, show all/subset counts accurately, and apply actions only to eligible nodes. Mixed toggle states should expose the next action consistently.

The `Group Nodes` action is available for multi-selection. Selecting one member thereafter selects all members. This is a selection relationship; it does not merge source files or content. Ungrouping, nested groups, and group membership after deletion remain unspecified.

## Resize behavior

Use behavior names in code and docs instead of the conflicting original nicknames:

| Lock Scale | Behavior | Meaning |
| --- | --- | --- |
| On | Resize viewport | Keep the application's content scale unchanged while changing its visible window; internal layout may reflow |
| Off | Scale content | Scale the content visually with its surrounding node |

The original prose calls Lock Scale nodes “scaled nodes,” but later reverses the apparent meaning of those names. The table above preserves the explicit explanation of the toggle. Lock Scale defaults off in the prototype. Images permit only proportional content scaling.

Non-image nodes support independent width and height through corner handles and horizontal/vertical edge resizing. Keep the opposite corner or edge fixed. For multi-node resizing, transform positions and dimensions relative to the shared anchor using the horizontal and vertical scale factors. Images preserve their own proportions: an image-only selection scales proportionally, while images in mixed selections fit proportionally inside their transformed slots. Dragging the upper-right corner anchors the lower-left corner. This supersedes the original requirement that every corner resize preserve the selected region's aspect ratio.

Apply each node's own resize behavior within that group transform. A viewport-resize node changes its window dimensions without changing content scale; a content-scale node scales its content. Mixed selections must retain this distinction. Constraints, minimum dimensions, and auto-collapse behavior during a group gesture need specification.

## Placement and stacking

Clicking the text tool arms a crosshair; the next canvas click places an empty text node and enters editing. Clicking a shape tool arms a crosshair; dragging draws its bounds. Escape cancels the active placement tool. Toolbar clicks alone do not immediately insert nodes.

A `Crop image` context action appears only for exactly one eligible expanded image; it opens the same crop tool as the top toolbar. Re-entering crop preserves the current image content scale and visible crop position, exposing the omitted source margins around it. Crop handles move at that fixed scale. Applying a changed crop reframes the node to the selected source region without scaling the photo; cancel restores the unchanged presentation. Reframing and crop metadata save together as one undoable board operation, and source bytes remain unchanged.

Right-click actions `Bring forward`, `Send backward`, `Bring to front`, and `Send to back` modify the board's back-to-front node ordering. A multi-selection retains its internal ordering. A step moves each selected run past one neighboring unselected layer, while front/back moves the selection as an ordered set to the relevant extreme. Layer changes are undoable board operations.

## Collapse and expansion

File-nodes can collapse through a context menu or the toolbar. An expanded rectangular file-node also collapses when `min(width, height) < 1` world unit, meaning one lattice spacing. The threshold is in world units; zooming the camera alone cannot trigger collapse. Reframing an image to a changed crop does not trigger resize-based collapse.

A collapsed node displays a file-type icon to the left of its filename. All nodes initially take the same collapsed size. Certain collapsed states can then be resized; the complete eligibility rule remains open.

Collapse preserves the previous expanded presentation. Collapse and expansion keep the same center. If a collapsed node moves, expansion restores its former appearance at the new center. For a node collapsed by shrinking below the threshold, retain the last valid expanded presentation; the precise capture point within the resize gesture must be decided to avoid restoring an already tiny rectangle.

Resizing an automatically collapsed node changes its collapsed presentation; it must never implicitly expand it. The explicit `Expand Node` menu action restores it. Unsupported file types stay collapsed and have no expand action. Folder nodes also have no expanded document view by default.

## Board and file operations

| Board operations | File operations |
| --- | --- |
| Add/remove a node, move, resize, group | Edit supported Word content or formatting |
| Collapse/expand and change presentation | Edit supported Excel content |
| Crop an image's board presentation | Other source writes explicitly supported by a future adapter |
| Edit board-owned text or shapes | |

Removing a file-node removes only the node instance. It does not delete or rename its source. Editing one instance of a shared file must eventually update every instance that renders that source.

Undo/redo arrows appear in the upper left only in board focus and apply only to board operations. Exact redo shortcuts, gesture coalescing, persistent history, and file-editor history integration are open decisions.

## Immediate visual feedback

Additions, deletions, and completed shape gestures update the visible board immediately while a shared command persists them asynchronously. Nodes have stable IDs before persistence so later moves, edits, and deletion can queue safely. Show a real shape outline during shape drawing, not a generic selection rectangle. Pending commands must retain later optimistic edits when earlier saves complete, and failed/stale commands must reconcile to committed state without claiming an unsuccessful save succeeded.

The More button toggles its context menu open/closed reliably, including clicks on its child elements. Right-click remains available independently.

Both ways of opening the shared folder picker support pointer dragging. After a small movement threshold, fade/dismiss the picker, show a rendered node preview under the pointer, and continue dragging on the board. Drop at the release position and restore the picker. Cancelled drags add no node. File shells (name and icon) appear immediately; source content may load lazily.
