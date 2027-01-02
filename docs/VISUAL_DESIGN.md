# Visual design

## Button feedback

Use native `<button>` elements for actions. Shared styles and the click handler in `design.js` automatically animate existing and dynamically created buttons and dropdown options. Icon buttons shrink to 80% and labeled controls to 96% over 45 ms. Activation restores full size over 110 ms, including quick taps and keyboard clicks. Disabled buttons and reduced-motion users skip the effect.

## Sliding selectors

Use the shared slider in `design.js` for video seeking and TensorBoard and W&B smoothing. Center a 15 px circular thumb on a 6 px rounded track. Use white over video and ultramarine on light panels. Fill the track up to the thumb and dim the remaining length.

On press, shrink the thumb to 12 px over 45 ms. Hold that size throughout the drag and return to 15 px over 110 ms on release. Keep the center, track and 24 px high input area stable. Preserve keyboard controls and the visible focus ring. Skip the animation for disabled sliders and users who prefer reduced motion.

## Shared design rule

**A change to a recurring design applies wherever that design appears.** When asked
to change a control or treatment in one place, find every instance, update the
shared component and check every consumer. Include dynamic dialogs, previews,
board nodes, keyboard states and narrow layouts. Preserve explicit user styling
and source document content. Record new decisions here.

Use [design.js](../chalkboard/web/design.js) for shared menus, icons and colors,
[style.css](../chalkboard/web/style.css) for layout and state, and
[index.html](../chalkboard/web/index.html) for static controls. Call
`Design.init(dialog)` once after creating a new dialog. Load the same CSS in
previews and full views.

## Canvas and coordinates

Use a clean white infinite canvas with no visible grid, lattice dots, origin marker, or coordinate labels. Remove the dot-rendering implementation rather than keeping a hidden toggle. The initial view centers on `(0, 0)`. Positive x points right; positive y points down.

World coordinates remain measured in lattice units even though the lattice is not drawn. Node positions and dimensions are in world units. Camera zoom changes their screen representation only. The prototype uses a top-left node anchor and 24 CSS pixels per world unit at zoom 1.

Place the map toggle beside Fit in the bottom-right controls. The minimap opens above them and follows the screen aspect ratio. Use the Fit framing for solid gray node silhouettes, omitting arrows, labels and file contents. Allow the overview to zoom out past the camera limit to include widely spaced nodes. Outline the part of the current viewport that overlaps the map. Once the overlap disappears, replace the outline with a gray dot where the direction from the map center to the viewport center crosses the border.

## Toolbar and controls

Place a clean floating toolbar with rounded corners at the top of the screen. Include a small folder icon for adding files, a serif capital `T` for the text tool only, and square, circle, and diamond shape tools. Use the line-chart icon to open the graph editor.

The folder action opens a floating Finder-style picker scoped to the working directory and its subdirectories. The fixed header shows the uneditable workspace directory name, with breadcrumb navigation below it. The picker uses 33 px rows. A 14 px chevron in a 24 px button before each folder turns down when its children appear, indented 20 px per level. The chevron shrinks on press and stays transparent over the row highlight on hover and press. Folder rows, the window title, drag previews and canvas cards share a warm brown manila SVG with a darker tab. Major file types use dedicated PNG icons. The footer has one `Add selected` button. Omit the editable path, Go, up arrow, separator line, explanatory caption, and Add this folder button. The close control in the header is a plain × with a gray hover background. Escape or a backdrop click also dismisses the picker. Explicit external references remain supported by the CLI, while the current picker stays within the workspace.

Append all contextual node actions to the existing top toolbar so it expands as needed. Do not create a second floating node toolbar. Text and shape selections expose font family, size, two style menus and horizontal/vertical alignment. The colored A opens font colors and independent bold, italic, underline and strikethrough toggles.

The arrow tool is a rising diagonal arrow. The contextual Arrow style button reflects the selected path and heads. Its rows control direction (left, both or right), head style and routing. Round solid heads with the same stroke joins as the video play icon. Show a 14 px solid blue dot for a snap candidate and a 12 px dot for a locked endpoint. Use a rounded zigzag for snake mode, circles for endpoints and small squares for adjustable segments.

The rectangle creation tool is a fixed square. The shape style button shows a live miniature of the selection with the current fill, border thickness, pattern, color and corners. Keep a fixed 20 px square viewport and limit visible outlines to 1–3 px in the miniature so the fill remains visible. Use 4 px dashes with 3 px gaps in the miniature so several dashes fit around its perimeter. Fit the miniature to whole pixels inside it and cap the aspect ratio at 3:1 in either direction to keep thin shapes legible. The same control styles the frame of a text node.

Show six tinted fill swatches and transparent as rounded squares, then six border colors as lines and a no-border control. Offer thin (1 px), medium (2 px, default) and thick (4 px) borders independently of color and the solid, dashed and dotted patterns. Show square and rounded corner options only for selections containing rectangles. Keep the panel open for successive choices. Escape closes it without clearing the selection.

Align three rows of fill swatches in eight columns. Start each row with a rainbow swatch followed by six presets. Only the solid row has a final transparent swatch. Each button previews the fill and applies color and style in one undoable edit. Stripes rise to the right with a 2 px line every 8 px on the board. Reuse the [two-crease sample](../chalkboard/web/icons/cardstock.svg) over each cardstock color. Text boxes only have solid swatches. Patterned swatches in mixed selections apply to shapes alone.

Use the same rainbow control before black in the font and border color rows. Opening it reveals a square with saturation increasing to the right and brightness increasing upward. A vertical strip sets the hue. The small dot previews the color during a drag. Commit the color on release so a single undo reverses a drag. Keep the text caret in place when picking a font color during editing.

Image selections expose Crop. Collapse remains available for eligible file-nodes. Avoid overlapping board shortcuts with an active file editor.

Place slightly slim solid arrows pointing left (undo) and right (redo) at the upper left; avoid curved arrows and a surrounding floating window. They are visible only in board focus and operate only on board history.

## Paginated documents

Use the same controls for PDFs, PowerPoint decks and future paginated readers.

- Start in single-page or single-slide view. Right-click one expanded node to switch to continuous vertical scroll view or back. Keep the current page visible when switching.
- Keep the filename and navigation in a fixed header. Put the previous arrow, editable current number, slash and total, and next arrow in that order at the right. Use tabular digits. Size the field to the digits currently shown plus a little padding. Grow and shrink it as the reader types or scrolls. Disable the arrows at the ends.
- Support direct jumps in both views. Double-click the number to select it, type a destination and press Enter. Escape restores the current number. In scroll view, keep the chosen number visible until the reader scrolls, even when several pages fit together.
- Fit pages to the available width in scroll view, preserve their proportions and leave a small gap between them. Center a lone page. Allow for the header, borders and margins when sizing new nodes so one standard page fits without scrollbars. Check A4 and US Letter for PDFs and both 16∶9 and 4∶3 for slides.
- Save explicit jumps and view changes per node with board undo. Scrolling updates the local indicator without adding history entries. Route wheel input to overflowing content and otherwise pan the board.

## Excel worksheet tabs

Size one pale green rounded bar to the sheet names at the bottom left of the workbook. A single sheet uses just that background. With multiple sheets, give only the selected name a slightly darker green rounded highlight. Let the bar scroll horizontally when the names exceed the available width.

## Typography

Use **Helvetica**, then Arial and the system sans-serif fallback on platforms
without Helvetica. Keep the same stack for UI, new text and shapes, graph nodes,
labels, legends, viewer controls, Markdown and Office previews. Honor explicitly
chosen fonts. Reserve monospace for code, source and aligned text file previews.
The font menu offers Helvetica, Georgia, Mono and Excalifont. Preview each
family in the menu. Use the bundled [Excalifont Regular](https://plus.excalidraw.com/excalifont)
for handwriting and installed system fonts for the other options.

| Role | Size and weight |
| --- | --- |
| Dialog title and graph title | 14 px, medium or bold |
| Field labels, buttons, dropdowns and text inputs | 13 px, regular |
| Toolbar values, file names, legend and chart ticks | 12 px, regular |
| Compact board status | 11 px, regular |
| New text and shapes | 24 px by default, resizable |

## Color

Use the named colors below as the starting point for both content tools and
graphs. The same color appears in each category's mark and legend swatch.
Keep legend text in ink for readability, particularly for yellow.

| Name | Value | Use |
| --- | --- | --- |
| Burnt Sienna | `#b65e3c` | Marks, borders, fills and text |
| Cadmium Red | `#cd4237` | Marks, errors and destructive actions |
| Cadmium Yellow | `#e8bc42` | Marks and highlights |
| Ultramarine Blue | `#120a8f` | Default data series, primary actions, focus and selection |
| Ink | `#292d2a` | Default UI text and icons |
| White | `#ffffff` | Canvas, content and floating surfaces |

Use muted gray `#626963` for secondary labels, `#e5e8e4` for 1 px dividers,
`#f1f3f0` for hover, and pale blue `#edf0ff` for selection. Indicate focus with a
2 px blue outline. Use a checkerboard for transparent fill and a slashed circle for no border.

## Reusable controls

Open every modal with `Design.openDialog(dialog)`. Initial focus belongs to
the window itself, with no outline. Tab moves to the first control and shows
its keyboard focus ring. Keep titles out of the tab order.

- **Windows.** Use a white surface with a 14 px radius, thin border, shadow and
  centered heading. Place the close button 15 px from the right edge. Use the
  folder picker's crossed, round-ended strokes for every dismiss control. The
  shared `.close-button` has a 17 px SVG in a 28 px transparent square, gray on
  hover, with an accessible action name. Keep primary actions in the lightly
  shaded footer at right. Show a row count or validation error at left.
- **Actions.** Use plain 20 px icons for toolbar tools and compact text for
  submit actions. Give Add selected, Save and Apply the same
  `.primary` treatment with blue background, white text and 6 px corners.
  Use plain buttons for Cancel and secondary actions. Keep disabled controls
  visibly muted and provide a keyboard focus ring.
- **Dropdowns.** Use the same custom listbox in the toolbar, graph editor and
  linked file suggestions. Show the value and a small chevron for fixed choices.
  Keep the workspace path editable. Open a white 9 px rounded panel near the
  trigger with 32 px rows. Show the current value with a pale blue background
  that stays blue on hover. Use gray hover only for unselected rows. When
  keyboard focus moves to another row, outline it in blue. Flip upward for
  space and scroll long lists. Support arrow keys, Enter, Escape and Tab.
  Use named comboboxes and expose selection state to assistive technology.
- **Graph editor.** Keep plot data and settings on the left, the live preview on
  the right and the save action in the footer. Stack the preview below the
  controls on small screens. Use the same type, colors and rendering in both
  preview and board node.

## Plot axes

Center each title along the full span of its axis, including when zero lies
inside the plot. Set the X title horizontally below the ticks and rotate the Y
title 90° counterclockwise to the left of its ticks. Draw a subtle zero line
when a numeric domain spans both signs. Keep categorical axes label-based.

## Training charts

Use a compact source heading with the run and a Metrics button. Match legend swatches to curves. Keep latest raw values in the legend, fade the raw trace behind the exponential average and show per-series values at the hover guide. Place the axis switches, smoothing slider and zoom controls along the bottom. Recompute plot bounds on window resize and leave board zoom to the camera.

## Node appearance

Expanded nodes show their content. Selected nodes expose the borders/handles needed to move and resize them. Collapsed file-nodes show a filename with a file-type icon at the left and begin at a common size. Folder nodes use a folder icon. Missing files appear as light gray squares with the required missing-file message.

Keep decorative UI minimal. Do not add arbitrary titles, subtitles, helper paragraphs, or labels that do not improve comprehension. Functional errors, selection counts, and necessary controls remain visible. Avoid adding product explanations or implementation details to the canvas.

## UI copy that earns its place

Every visible word should add useful information or help the user make a decision. Do not add labels, instructions, captions, titles, or subtitles that repeat an obvious visual interaction. For example, **do not put “Drag to select an area” next to photo cropping controls**: people familiar with editing a photo already understand that action, and the sentence adds clutter. Crop directly on the board using the image and handles. Necessary action names such as Apply/Cancel, informative errors, and meaningful selection counts remain appropriate. Use accessible names for icon buttons without adding redundant visible prose.
