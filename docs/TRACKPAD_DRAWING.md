# Trackpad drawing on macOS

**Research and proposal only.** No drawing mode has been implemented
or tested on a physical MacBook.

## Can a browser get raw trackpad data?

**Yes for unaccelerated movement.** A web page can ask macOS for
changes in pointer position before pointer acceleration is applied.
That may be enough to preserve the shape of a drawing.

**Absolute finger positions require a native Mac component.** Ordinary
browser input doesn't tell us where a finger is on the trackpad or
when it lifts off the surface.

## Why acceleration matters

Move a finger slowly to the right, then quickly back to the starting
point. With pointer acceleration, the fast return can move the cursor
farther than the slow outward stroke. Your finger ends up where it
started while the cursor overshoots.

That helps with precise pointing and quick trips across the screen.
When drawing a circle, though, speeding up through part of the curve
can stretch that section and leave a gap where the ends should meet.

## Browser option — unaccelerated movement

The [Pointer Lock API][lock] has an option called
`unadjustedMovement: true`. While the pointer is locked, the page
receives relative movement through `movementX` and `movementY`.
Chalkboard could add those changes to a virtual pencil's position
using a constant sensitivity.

[Chromium's macOS implementation][chromium] reads Apple's
`kCGEventUnacceleratedPointerMovementX` and
`kCGEventUnacceleratedPointerMovementY` fields. This works without
changing the Mac's system-wide tracking settings.

| Capability              | Ordinary input | Unadjusted lock |
|-------------------------|----------------|-----------------|
| Pointer acceleration    | OS setting     | Bypassed        |
| Relative motion         | Yes            | Yes             |
| Finger position on pad  | No             | No              |
| Finger down and lift    | No             | No              |
| System cursor visible   | Yes            | No              |
| Extra installation      | None           | None            |

### Desktop browser support

[MDN's compatibility data][compat] lists these first versions for
the unadjusted movement option.

| Browser | First version |
|---------|---------------|
| Chrome  | 88            |
| Edge    | 88            |
| Safari  | 18.4          |
| Firefox | 152           |

[Google's overview][google] lists macOS 10.15.1 or later for Chrome.
The [interactive demo][demo] lets you compare the two modes.

**The open question is fidelity on a real MacBook.** Support for the
API doesn't establish that each millimeter of finger travel produces
the same movement at every speed. Filtering and rounding may still
affect small strokes. A successful pointer lock alone also doesn't
prove the browser honored the unadjusted movement option.

## Native option — absolute finger positions

Apple's [trackpad event guide][apple] describes how a Mac app can use
[`NSTouch`][touch] to access individual contacts on the trackpad.

- `normalizedPosition` gives each finger's position from 0 to 1
  along each axis.
- `identity` lets the app follow each finger across events.
- Touch phases indicate when fingers land, move, or lift.
- `deviceSize` gives the dimensions of the touch surface.

This would let us map the trackpad to a drawing area like a small
graphics tablet. We'd need a native Mac app or wrapper to collect
those touches. For a remote board, that component would run on the
Mac where the trackpad is connected.

## Proposed Chalkboard interaction

Try the browser approach first. Input stays in the Mac's browser
even when the board itself is hosted on a remote Linux machine.

1. Select the pencil and click the canvas to enter drawing mode.
2. Request unadjusted pointer lock. If unavailable, offer ordinary
   drawing and make clear which mode is active.
3. Draw a virtual pencil where the system cursor disappeared.
4. Move one finger to position the pencil at a fixed sensitivity.
5. Hold a key to draw and release it to lift the pencil. This lets
   the drawing finger glide without holding down the trackpad.
6. Press Escape to exit. If the browser releases the lock or loses
   focus, end the stroke and restore ordinary controls.

Keep sensitivity and smoothing independent. If this becomes a board
feature, agents should be able to create and inspect the same strokes
using board coordinates without simulating trackpad gestures.

## First experiment

Compare three modes on the same MacBook in Chrome and Safari.

| Mode | Input                                   |
|------|-----------------------------------------|
| A    | Ordinary browser movement               |
| B    | Unaccelerated movement                  |
| C    | Unaccelerated movement, light smoothing |

Use the same canvas zoom and stroke activation key in all modes.
Match sensitivity at a comfortable speed before comparing them.

1. **Test acceleration directly.** Move slowly between two fixed
   points on the pad and quickly back without lifting your finger.
   Measure how far the pencil ends from its starting point. Repeat
   with the speeds reversed and compare several attempts per mode.
2. **Trace circles at varying speeds.** Compare the shapes and the
   gaps between the ends of each stroke.
3. **Draw squares.** Look for sides that stretch and corners that
   smoothing rounds off.
4. **Write your name.** Compare legibility, lag, and comfort.

If B reduces drift and improves shape accuracy over A, pursue the
browser mode. Use C to decide whether smoothing helps enough to
justify any added lag. Investigate native input if drift persists
or if drawing by touch and lifting a finger is essential.

[lock]: https://www.w3.org/TR/pointerlock-2/
[chromium]: https://chromium.googlesource.com/chromium/src.git/+/refs/tags/124.0.6353.1/content/common/input/web_input_event_builders_mac.mm#149
[compat]: https://github.com/mdn/browser-compat-data/blob/main/api/Element.json
[google]: https://web.dev/articles/disable-mouse-acceleration
[demo]: https://codepen.io/web-dot-dev/pen/jEPjYBv
[apple]: https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/EventOverview/HandlingTouchEvents/HandlingTouchEvents.html
[touch]: https://developer.apple.com/documentation/appkit/nstouch
