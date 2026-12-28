# Visual design

## Canvas and coordinates

Use a clean white infinite canvas covered with very light gray lattice dots. Make the origin dot slightly darker and slightly larger, without labeling coordinates or adding grid numbers. The initial view centers on `(0, 0)`. Positive x points right; positive y points down.

One world unit is one lattice spacing. Node positions and dimensions are in world units. Camera zoom changes their screen representation only. World-to-screen pixel mapping and the position anchor convention have not been selected.

## Toolbar and controls

Place a clean floating toolbar with rounded corners at the top of the screen. Include a small folder icon for adding files, a capital `T` for text, and square, circle, and diamond shape tools. A graph icon is intended to open the future manual plot builder; whether to show it before that feature exists is undecided.

The folder action opens a floating picker that supports selecting files and folders in the working directory, subdirectories, or explicitly chosen external locations. A native macOS picker is acceptable if it supplies the required paths; the design must also support Linux. Drag and drop provides another way to add files, including images.

Show contextually useful actions when nodes are selected or focused, including collapse for eligible file-nodes. When editing text or shape text, reveal font family, font size, and color controls in the top bar. Avoid overlapping board shortcuts with an active file editor.

Place undo and redo arrows at the upper left. They are visible only in board focus and operate only on board history.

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
