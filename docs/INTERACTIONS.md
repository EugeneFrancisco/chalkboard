# Board and node interactions

## Focus and selection

The later, detailed click rules in the original specification govern: a single click selects a node; a double click enters its editor. The opening description loosely associated any click with node focus. That discrepancy is recorded in [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md).

| Input or state | Required behavior |
| --- | --- |
| Single click on a node | Select it; remain in board focus |
| Double click on an editable node | Enter node focus / edit mode |
| Enter with one text node or shape selected | Enter its editor, selecting existing text or placing an empty cursor |
| Double click the toolbar font size | Select the entire number so typing replaces it |
| Command/Ctrl+C or Copy in the node menu | Copy the current selection in board focus |
| Command/Ctrl+V or Paste on blank canvas | Center copies on the current pointer or the original right-click position |
| Escape from node focus | Return keyboard ownership to the board |
| Click outside an active editor | Return to board focus |
| Command/Ctrl+B or Command/Ctrl+I | Toggle bold or italic on selected notes and shape labels. While editing, keep the caret and apply the style to the active label only. |
| Command+Z in board focus | Undo a board operation |
| Command+Z in node focus | Route undo to the active editor |
| Right click on a node | Select the target and open its context menu; preserve a relevant multi-selection when the target is already selected |

Selection alone never makes typing edit source content. Collapsed nodes have no editable content until expanded. Text and shape editing is a board operation even though it occurs in node focus: focus determines input ownership, while operation type determines what is persisted. Text style changes made with the A menu or keyboard while editing are committed with the text when the editor closes. In board focus, formatting applies to eligible selected nodes in one undo step. For a mixed selection a toggle first enables the style on all eligible nodes.

## Find text

Command/Ctrl+F opens the left search panel and captures the selection. An empty selection searches the whole board. Opening Find again after changing the selection updates the scope. The search field accepts literal, case-insensitive text. Enter or **Search** submits the query.

With one node selected, go straight to the first match. For a group of nodes or a whole board, show the results and outline matching nodes in yellow without moving the camera or changing a file's view. One card represents one occurrence, including repeated matches in the same paragraph or cell. Each card shows a snippet and a miniature or a file path. Short cell neighbors appear beside a matching spreadsheet cell when space permits.

Click a card or press Enter to center its node next to the panel and reveal the match. Enter advances through the results and wraps. Shift+Enter steps back. Restore the previous file's sheet, page and scroll position on leaving it. A collapsed file opens temporarily for the visit. Escape or × closes Find, restores the last file, and leaves the camera at the last destination. The board selection and undo history stay intact.

## Board gestures

In board focus, dragging on empty canvas draws a selection rectangle. Include a node if and only if its entire bounds are enclosed. Partial overlap is insufficient. Boundary inclusivity and group interactions need a precise implementation decision.

Board dragging and selection must not select browser text or leave blue selection ranges. Text selection is enabled only inside the active editor. Native document preview scrollbars and wheel scrolling operate inside the preview when it actually overflows in the gesture direction, without moving its node. When the preview fits and cannot scroll in that direction, two-finger scrolling pans the board instead. Pinch/Ctrl-wheel zoom continues to affect the board. Overflowing previews retain native scrolling at their scroll limits. Dragging the preview body or its header moves the node; distinguish actual scrollbar targets from body drags.

Two-finger trackpad movement pans and pinching zooms. While editing board text or a shape label, pinching, Ctrl/Command-wheel and the canvas zoom buttons zoom the board and preserve the caret or text selection. Pan and zoom leave node world coordinates unchanged. Selected nodes can be dragged to reposition them. Mouse-only pan controls, selection modifiers, and Linux shortcut equivalents remain open.

Training charts move like other file windows. Double-click to choose tags. The magnifier arms a single horizontal drag on the plot for [chart zoom](PROTOTYPE.md#training-logs). Escape cancels it. Pinch and modified wheel gestures still zoom the board. Dragging the smoothing slider previews the curve and commits once on release.

### Linking a file to a graph

Drag one workspace CSV or NumPy node onto **Add graph**. While the pointer is over the
button, the file appears as a collapsed card above the toolbar. Moving off the
button restores its previous appearance and continues the move. Releasing on
the button returns the node to its starting position and opens the graph editor
with **Link CSV** or **Link NumPy** and the workspace-relative path already set.
NumPy graphs start with the source node’s array and slice. Subsequent changes
to the graph and the source node’s slice are independent. A previously
collapsed file stays collapsed. Only **Save graph** adds a node and an undo step.
Multi-node drags and files outside the workspace keep their usual move behavior.

## Context menus and grouping

Copy takes a snapshot of the selected nodes in this viewer tab. Editing or removing the originals leaves the snapshot intact. Reloading clears it. Editors retain native text copy and paste. Right-clicking blank canvas offers Paste even when other nodes are selected. Paste is disabled until nodes have been copied.

Paste centers the combined bounding box at the target. It selects the new nodes, places them in front in their original relative order, preserves spacing and recreates groups independently. Each paste takes one undo step. File nodes share their source references. Board-owned content is independent.

File-nodes expose `Collapse Node` and `Expand Node` when applicable. Type-specific actions are listed in [NODE_TYPES.md](NODE_TYPES.md).

For several selected nodes, present the union of available actions. Apply an action only to eligible selected nodes. Include the affected count, as in `Collapse 3 of 5 Nodes`. For a single selected node, use the action name without “all nodes” or a redundant count.

The `Group Nodes` action is available for multi-selection. Selecting one member thereafter selects all members. This is a selection relationship; it does not merge source files or content. Ungrouping, nested groups, and group membership after deletion remain unspecified.

## Resize behavior

**Window resizing** changes a node's viewport while retaining its preferred content size. **Scaling** changes content size with the node. Images and videos scale proportionally. All other nodes use window resizing.

Corner handles change width and height independently for window resizing. Each edge changes one dimension. The opposite edge or corner stays fixed. A multi-selection resizes its node windows and repositions the nodes around the shared anchor. Images and videos in a mixed selection scale proportionally within their allotted bounds. A selection containing only images and videos scales proportionally.

Expanded text file previews display their preferred font size while there is room for 20 monospace characters across and four lines down, allowing for the header and padding. Below either threshold, the rendered text shrinks to fit and returns to its preferred size as space allows. Resizing a text node fixes its bounds. Its text wraps and shrinks to fit just like a shape label. Moving it preserves its sizing mode.

## Placement and stacking

Select the arrow tool (A), click the first endpoint and move the pointer to preview the arrow. Click again to place the second endpoint. A continuous drag also places both ends in one undo step. Escape cancels the preview. The first arrow defaults to a straight line with a solid head at the second endpoint. New arrows reuse the most recently chosen heads and routing. Selecting an arrow in this viewer picks up its style. Drawing or styling one saves the choice in board history.

A solid blue dot indicates a nearby lock while drawing or moving an endpoint. Hold Alt/Option to drop a free endpoint near a border. Select the line to expose circular tip handles and the Arrow style menu. A filled handle indicates a lock. Drag a tip away to detach it. Dragging the line moves its free tips. A single arrow has no box resize handles.

In snake mode, drag a square handle across its segment to shift the bend, including over a node the arrow is locked to. Dragging a sufficiently long end segment adds turns to keep the tip fixed. Changing the endpoints or choosing snake mode again resets the route. Escape cancels a drag.

The text tool arms a crosshair. Click to start a note that grows as you type, or drag in either direction to set the typing area. A horizontal drag reserves one line of height. Both click and drag enter editing on release. Choose a shape tool and drag to draw its bounds. Escape cancels the active placement tool and returns keyboard focus to the canvas. Toolbar clicks alone do not immediately insert nodes.

A `Crop image` context action appears only for exactly one eligible expanded image; it opens the same crop tool as the top toolbar. Re-entering crop preserves the current image content scale and visible crop position, exposing the omitted source margins around it. Two-finger pan, pinch, and the zoom controls can bring offscreen margins into view while cropping. Applying a changed crop reframes the node to the selected source region without scaling the photo; cancel restores the unchanged presentation. Reframing and crop metadata save together as one undoable board operation, and source bytes remain unchanged.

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

In the toolbar picker and folder contents window, each click on a folder’s arrow shows or hides its indented children. Double-clicking the arrow toggles twice and leaves the current location unchanged. The arrow does not select the folder or start a drag. Click anywhere else on the row to select the folder without changing its expansion. Double-click the row at the browser’s normal speed or press Enter to enter the folder and update the breadcrumbs. Left and Right collapse or expand branches and move between parents and children. Up and Down follow visible rows. Space selects the focused row. Shift selects a visible range and Command or Control toggles individual selections without opening folders. Collapsing a branch clears selections inside it.

Drag any visible file or folder by its icon, name or row background without changing which branches are open. After a small movement threshold, fade/dismiss the picker, show a rendered node preview under the pointer, and continue dragging on the board. Drop at the release position and restore the picker. Cancelled drags add no node. File shells (name and icon) appear immediately; source content may load lazily.
