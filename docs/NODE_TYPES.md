# Node types and editing contracts

## Shared contracts

Every node has a stable node ID and presentation state. File-nodes also refer to a source that can be shared by multiple node instances. Board-owned content may be serialized inside `.chalkboard/`; referenced source file contents may not be copied there.

Single click selects; double click edits when supported. Context-menu actions apply only to eligible members of a selection. [INTERACTIONS.md](INTERACTIONS.md) defines common behavior and [ARCHITECTURE.md](ARCHITECTURE.md) defines safe source writes.

A future adapter contract should report rendering, editing, expansion, resize, and context-menu capabilities explicitly. This is a proposal rather than a selected plugin interface.

## Word documents

Render the document in its node. Support basic text changes and font family/size changes. Edits update the actual Word file.

Evaluate existing open source rendering and editing software before implementing an editor from scratch. File fidelity is a central risk: an editor must not silently discard unsupported document structures when saving. Exact extensions, supported formatting, and fidelity acceptance fixtures remain to be chosen. Do not infer legacy `.doc` support from the general term “Word.”

## Excel workbooks

Render a workbook, allow switching sheet tabs, and permit basic spreadsheet editing that writes to the actual workbook. Evaluate existing open source spreadsheet software.

Exact supported formats, formulas, formatting, charts, macros, and other workbook features require decisions and fidelity checks. A basic editor must not silently destroy features it does not display. Handling of sheet selection and scroll position as presentation state needs to be specified.

## Images

Show the image and preserve its proportions during resizing. Image nodes only scale content; they do not support changing a viewport independently of scale.

Expose Crop in the main toolbar when a single expanded image is selected. Crop directly on the board around the image, using handles and integrated Apply/Cancel/Reset actions. Do not open a separate crop window or add an instructional caption. Persist a normalized source rectangle on the node and render that region; do not write the original image. Crop is undoable. Crop is board presentation state and must not modify image bytes. Support a broad range of image formats; the exact list is open. How the universal Lock Scale item is represented for images is also open.

## Folders

Show a collapsed node with a folder icon. Folders have no expanded document view by default. `View Folder Contents` opens a floating contents window. Define navigation, placement from the window, sorting, and dismissal later; do not assume it is a full file manager.

## Board-owned text

Text nodes resemble Notion or Excalidraw text. Their bounding box grows horizontally with text. Default resizing scales the text. Double click exposes text editing and highlights the existing text for replacement or editing. `Shift+Enter` inserts a line break; `Enter` exits to board focus.

When selected or editing, append controls in the top toolbar for font family, size, independent font/border/fill colors, and horizontal/vertical alignment. Text changes affect board state only.

## Board-owned shapes

Initially provide square, circle, and diamond tools. In selection mode, expose intuitive draggable borders/handles for resizing and manipulating the shape. Double click reveals an internal editable text region.

The shape's dimensions do not grow with its text. Text wraps inside the shape and shrinks in font size when necessary to fit. Deleting text allows it to grow again. **Proposed interpretation:** retain a user-chosen font size as the desired size and shrink the effective rendered size only when needed, growing back up to the desired size when space permits. Font limits, padding, and exact fit calculations are open.

Reveal the same integrated text controls for shapes. Entering edit mode preserves text alignment and its fitted display position. Font color and border color are independent fields; changing one must not change the other. Pressing Enter with a single shape selected enters its editor and highlights its existing text; Enter while already editing a shape inserts a line break, and Escape ends editing.

## Unsupported and missing sources

Unsupported files appear as collapsed filename/icon nodes. They may be resized as permitted for collapsed nodes, but have no `Expand Node` action and no file editor.

When a referenced file is deleted or cannot be found, display a light gray square with the message `{Filename} can’t be found.` Keep the node's identity and reference state so tracking or future relinking can recover it. Exact relinking and restoration UX are open.

## Deferred adapters

| Type | Current intent |
| --- | --- |
| TensorBoard | Future visualization; details TBD |
| Weights & Biases (W&B) | Future integration; details TBD |
| PyTorch / `.pt` | Intended as read-only file content; board presentation operations remain available |
| NumPy | Future tensor/array visualization; editing policy TBD |
| Text / Python / other code files | Mentioned as future file types; rendering and editing details TBD |
| Graphs | Graph toolbar tool should open a floating manual plot builder; schema and interactions TBD |
| Videos | Future display/playback; details TBD |

The initial description mentions Python files as an example of the broader vision; it does not define a code editor requirement yet.
