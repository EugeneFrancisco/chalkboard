# Visual design

## Canvas and coordinates

Use a clean white infinite canvas with no visible grid, lattice dots, origin marker, or coordinate labels. Remove the dot-rendering implementation rather than keeping a hidden toggle. The initial view centers on `(0, 0)`. Positive x points right; positive y points down.

World coordinates remain measured in lattice units even though the lattice is not drawn. Node positions and dimensions are in world units. Camera zoom changes their screen representation only. The prototype uses a top-left node anchor and 24 CSS pixels per world unit at zoom 1.

## Toolbar and controls

Place a clean floating toolbar with rounded corners at the top of the screen. Include a small folder icon for adding files, a capital `T` for text, and square, circle, and diamond shape tools. A graph icon is intended to open the future manual plot builder; whether to show it before that feature exists is undecided.

The folder action opens a floating Finder-style picker scoped to the working directory and its subdirectories. The fixed header shows the uneditable workspace directory name, with breadcrumb navigation below it. Files and folders are selectable; folders can also be opened for navigation. Use dedicated PNG icons for folders and major file types. The footer has one `Add selected` button. Omit the editable path, Go, up arrow, separator line, explanatory caption, and Add this folder button. The close control in the header is a plain × with the same gray hover background as the arrow buttons. Escape or a backdrop click also dismisses the picker. Explicit external references remain supported by the CLI, while the current picker stays within the workspace.

Append all contextual node actions to the existing top toolbar so it expands as needed. Do not create a second floating node toolbar. Text and shape selections expose font family, size, separate font/border/fill color dropdowns, and horizontal/vertical alignment. Font color uses a plain colored A without an underline, border color a solid line indicator without a dashed decoration, and fill color a solid swatch. Image selections expose Crop. Collapse remains available for eligible file-nodes. Avoid overlapping board shortcuts with an active file editor.

Place slightly slim solid arrows pointing left (undo) and right (redo) at the upper left; avoid curved arrows and a surrounding floating window. They are visible only in board focus and operate only on board history.

## Typography and colors

Use Helvetica for menus. Provide four default content font choices:

- A monospaced code-like font; exact choice TBD.
- Helvetica.
- A serif font; exact choice TBD.
- Excalidraw's Excalifont.

The default shape/text palette is black, white, and close approximations to Burnt Sienna, Cadmium Red, Cadmium Yellow, and Ultramarine Blue. Text and borders use full-strength colors. Fills use pale tints for legibility with black text, with white and transparent also available.

The implementation must decide how to provide Helvetica consistently on Linux and how to obtain and distribute Excalifont with the appropriate license. Font downloads and engine research are future implementation tasks; no dependency or font asset has been chosen or fetched for this specification.

## Node appearance

Expanded nodes show their content. Selected nodes expose the borders/handles needed to move and resize them. Collapsed file-nodes show a filename with a file-type icon at the left and begin at a common size. Folder nodes use a folder icon. Missing files appear as light gray squares with the required missing-file message.

Keep decorative UI minimal. Do not add arbitrary titles, subtitles, helper paragraphs, or labels that do not improve comprehension. Functional errors, selection counts, and necessary controls remain visible. Avoid adding product explanations or implementation details to the canvas.

## UI copy that earns its place

Every visible word should add useful information or help the user make a decision. Do not add labels, instructions, captions, titles, or subtitles that repeat an obvious visual interaction. For example, **do not put “Drag to select an area” next to photo cropping controls**: people familiar with editing a photo already understand that action, and the sentence adds clutter. Crop directly on the board using the image and handles. Necessary action names such as Apply/Cancel, informative errors, and meaningful selection counts remain appropriate. Use accessible names for icon buttons without adding redundant visible prose.
