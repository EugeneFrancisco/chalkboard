# Node types and editing contracts

## Shared contracts

Every node has a stable node ID and presentation state. File-nodes also refer to a source that can be shared by multiple node instances. Board-owned content may be serialized inside `.chalkboard/`; referenced source file contents may not be copied there.

Single click selects; double click edits when supported. Context-menu actions apply only to eligible members of a selection. [INTERACTIONS.md](INTERACTIONS.md) defines common behavior and [ARCHITECTURE.md](ARCHITECTURE.md) defines safe source writes.

A future adapter contract should report rendering, editing, expansion, resize, and context-menu capabilities explicitly. This is a proposal rather than a selected plugin interface.

## PDF documents

A PDF node starts with one read-only page fitted to the window width. The default 18 × 27 window fits a full portrait A4 or US Letter page and the header without scrolling. A single page is vertically centered when there is room. Right-click to switch between page view and continuous scroll view. The fixed header tracks the visible page and provides previous, next and direct page navigation. Double-click the current number to select it, enter a page and press Enter. Explicit jumps and view changes are undoable board edits, independent across instances. Scrolling stays local to avoid recording each passing page in board history. Switching views carries the visible page across. Resizing, collapsing and removing a node leave the source unchanged.

## PowerPoint presentations

A `.pptx` node starts in slide view at slide 1. The whole slide fits below the header and stays centered as either edge moves. Right-click to switch between slide view and continuous vertical scroll view. The default 24 × 20 window fits one full 16∶9 or 4∶3 slide in scroll view without scrollbars. Previously saved windows keep their dimensions.

The [shared document controls](VISUAL_DESIGN.md#paginated-documents) track the visible slide and support jumps in both views. Page Up and Page Down step through a single selected deck. Board history, copies and collapse preserve each instance's view and explicit slide choice. If a deck gets shorter, the viewer shows its last slide while keeping the requested number for later.

## Word documents

The read-only `.docx` preview renders body paragraphs, common heading styles, basic run formatting, and tables inside a scrollable node.

Future editing should support basic text and font changes that save back to the Word file. Evaluate existing open-source editors and validate that unsupported document structures survive a round trip before enabling writes.

## Excel workbooks

The read-only `.xlsx` preview shows visible worksheets in tabs and displays saved cell values. Formulas show the saved result when present and the formula otherwise. Sheet switching is local to each node during the viewing session.

Future editing should support basic cell changes that save back to the workbook. Evaluate existing open-source spreadsheet editors and check formula, formatting, chart, and macro fidelity before enabling writes.

## Images

Size new frames to the displayed image aspect ratio, including camera rotation and any initial crop. Scale the image proportionally during a resize gesture. The viewer supports PNG, JPEG, GIF, WebP, BMP, HEIC and HEIF.

Expose Crop in the main toolbar and the right-click menu when a single expanded image is selected. Crop directly on the board with handles and integrated Apply, Cancel, and Reset actions. Reopening a crop reveals the omitted source margins at the current image scale and position. Store the normalized source rectangle and new node bounds together as one undoable board operation. The original image file remains intact.

## Folders

Show a collapsed node with a folder icon. Folders have no expanded document view by default. Double-clicking the node or selecting `View Folder Contents` opens a floating contents window. Close the window with the × in its header, Escape, or a backdrop click.

## Board-owned text

Text nodes start with a transparent fill and border and top-left alignment. Click to place a note that grows as you type. Drag to set fixed bounds, or resize an existing note to fix its bounds. Fixed notes use the rectangular shape label area and wrap and fit during both editing and display. They keep their dimensions through text and font changes. Older notes without a sizing flag use their saved bounds.

Double-click or press Enter with one text node selected to edit and select its existing text. While editing, `Shift+Enter` inserts a line break and `Enter` returns to board focus.

When selected or editing, append controls in the top toolbar for font family, size, independent font/border/fill colors, and horizontal/vertical alignment. The A menu also toggles bold, italic, underline and strikethrough for the entire note or shape label. Text changes affect board state only.

## Board-owned shapes

Initially provide square, circle, and diamond tools. In selection mode, expose intuitive draggable borders/handles for resizing and manipulating the shape. Double click reveals an internal editable text region.

Rectangles start with a white fill, ink border and square corners. Rounding uses 15% of the shorter side for the radius. Ellipses and diamonds retain their transparent default fill. Shapes and text support thin, medium and thick borders independently of color and the solid, dashed and dotted patterns. Existing fills are preserved.

Shape fills support solid color, diagonal stripes and procedurally shaded cardstock. Solid is the default, including on existing boards. Cardstock uses the immutable node ID and dimensions for repeatable folds. Crease crossings can shift the outline by up to 2 px in either direction, with smaller offsets around narrow tips and nearby crossings. The same outline clips the fill and carries the border. Selection, arrow anchors and text layout retain the original geometry. Resize gestures show a solid fill until release, then render once at the committed dimensions. A pasted shape gets its own pattern.

The shape's dimensions stay fixed while typing. First entry, editing and resizing use the same label area. Rectangles reserve the border width plus 3 px on each side. Diamonds reserve 25% and ellipses 16% per side, measured against the respective axis so a wider shape keeps its vertical space. Labels wrap and shrink only as needed, retaining the chosen font size in board state. Deleting text or enlarging the shape restores the chosen size when space permits.

Reveal the same integrated text controls for shapes. Entering edit mode preserves text alignment and its fitted display position. Font color and border color are independent fields; changing one must not change the other. Pressing Enter with a single shape selected enters its editor and highlights its existing text; Enter while already editing a shape inserts a line break, and Escape ends editing.

## Board-owned arrows

Arrows have two independent endpoints. They default to a single solid head and a straight line. Straight heads follow the line even when locked. The Arrow style menu puts heads on the left, right or both ends, switches between rounded solid and open heads, and chooses straight or snake routing. The button and menu follow the current positions of each selected arrow’s endpoints. For a vertical arrow, the top counts as left and the bottom as right. Crossing the endpoints keeps each head and lock on its original endpoint. See [arrow commands](../chalkboard/AGENTS.md#arrow-nodes) for placement and editing.

Free snake ends run horizontally if the span is wider than tall or square, vertically otherwise. The central segment starts halfway across that span. A lock forces a perpendicular departure or approach at its side. Manual segment positions can cross attached nodes. Automatic routing prefers short paths with few turns, leaving room for the heads and going around the attached boxes where possible. It uses rounded corners with a smaller radius on short runs. Tight gaps may shrink the heads and clearance. Unrelated nodes are outside the routing calculation. Overlapping targets can force a crossing.

Locks follow the target instance through movement, resizing, crop, collapse and expansion. Rectangular targets expose all four edges. Each rounded corner splits at 45° between its two adjacent sides. Ellipses and diamonds use their four poles. Deleting a target releases the endpoint in place. Paste remaps locks within the copied set and releases other endpoints.

## Unsupported and missing sources

Unsupported files appear as collapsed filename/icon nodes. They may be resized as permitted for collapsed nodes, but have no `Expand Node` action and no file editor.

The installed preview rules determine expandability for new and saved cards, including cards restored by undo or redo. When support arrives, the original card gains the Expand action on reopening. Recognition alone preserves its identity, geometry, group, collapse state, and board revision. Expanding it is a normal undoable board edit.

When a referenced file is deleted or cannot be found, display a light gray square with the message `{Filename} can’t be found.` Keep the node's identity and reference state so tracking or future relinking can recover it. Exact relinking and restoration UX are open.

## Other implemented previews and graphs

Supported text and code files have read-only previews. Markdown supports [source editing](PROTOTYPE.md#markdown-prototype). The [graph builder](PROTOTYPE.md#graphs) supports inline data, workspace CSV and NumPy references, and functions. Videos start paused. Click toggles playback, hover reveals play/pause and seeking, and dragging moves the window.

## NumPy arrays

Open a `.npy` file as a read-only table. A `.npz` archive opens its first named array and offers a menu to switch arrays. A scalar occupies one cell, a vector uses one column and a matrix displays directly. For higher ranks, the first two dimensions supply rows and columns by default. Each other dimension starts at index zero.

Keep dimension choices and fixed indices with each node so users can compare slices of one source. Changing a slice is an undoable board operation. Array values stay in the source. See [controls and limits](PROTOTYPE.md#numpy-arrays) and [agent commands](../chalkboard/AGENTS.md#numpy-nodes).

## Training logs

TensorBoard and Weights & Biases nodes show read-only local scalar histories. Add an event file, a W&B run file or a legacy W&B history file through the ordinary file picker. One file supplies each chart. Every instance stores its own choice of tags, colors, smoothing, axes and zoom. Like a PDF page selection, those settings survive collapse, duplication and reopening. A newly logged tag can satisfy an existing selection. See [controls and limits](PROTOTYPE.md#training-logs) and [agent calls](../chalkboard/AGENTS.md#training-metrics).

## Deferred adapters

| Type | Current intent |
| --- | --- |
| PyTorch / `.pt` | Intended as read-only file content; board presentation operations remain available |
| General code editing | Editing scope and source safety requirements remain open |
