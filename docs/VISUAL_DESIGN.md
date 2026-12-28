# Visual design

## Canvas and coordinates

Use a clean white infinite canvas covered with very light gray lattice dots. Make the origin dot slightly darker and slightly larger, without labeling coordinates or adding grid numbers. The initial view centers on `(0, 0)`. Positive x points right; positive y points down.

One world unit is one lattice spacing. Node positions and dimensions are in world units. Camera zoom changes their screen representation only. World-to-screen pixel mapping and the position anchor convention have not been selected.

## Toolbar and controls

Place a clean floating toolbar with rounded corners at the top of the screen. Include a small folder icon for adding files, a capital `T` for text, and square, circle, and diamond shape tools. A graph icon is intended to open the future manual plot builder; whether to show it before that feature exists is undecided.

The folder action opens a floating Finder-style picker scoped to the working directory and its subdirectories. The fixed header shows the uneditable workspace directory name, with breadcrumb navigation below it. Files and folders are selectable; folders can also be opened for navigation. Use dedicated PNG icons for folders and major file types. The footer has one `Add selected` button. Omit the editable path, Go, up arrow, top close X, separator line, explanatory caption, and Add this folder button. Escape or a backdrop click dismisses the picker. Explicit external references remain supported by the CLI, while the current picker stays within the workspace.

Append all contextual node actions to the existing top toolbar so it expands as needed. Do not create a second floating node toolbar. Text and shape selections expose font family, size, separate font/border/fill color dropdowns, and horizontal/vertical alignment. Font color uses an A indicator, border color a line indicator, and fill color a solid swatch. Image selections expose Crop. Collapse remains available for eligible file-nodes. Avoid overlapping board shortcuts with an active file editor.

Place solid block arrows pointing left (undo) and right (redo) at the upper left; avoid curved arrows. They are visible only in board focus and operate only on board history.

## Typography and colors

Use Helvetica for menus. Provide four default content font choices:

- A monospaced code-like font; exact choice TBD.
- Helvetica.
- A serif font; exact choice TBD.
- Excalidraw's Excalifont.

The default shape/text palette is black, white, and close approximations to Burnt Sienna, Cadmium Red, and Cadmium Yellow. Exact color tokens remain open.

The implementation must decide how to provide Helvetica consistently on Linux and how to obtain and distribute Excalifont with the appropriate license. Font downloads and engine research are future implementation tasks; no dependency or font asset has been chosen or fetched for this specification.

## Node appearance

Expanded nodes show their content. Selected nodes expose the borders/handles needed to move and resize them. Collapsed file-nodes show a filename with a file-type icon at the left and begin at a common size. Folder nodes use a folder icon. Missing files appear as light gray squares with the required missing-file message.

Keep decorative UI minimal. Do not add arbitrary titles, subtitles, helper paragraphs, or labels that do not improve comprehension. Functional errors, selection counts, and necessary controls remain visible. Avoid adding product explanations or implementation details to the canvas.
