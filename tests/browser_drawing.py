"""Exercise drawing on a disposable board with deterministic pointer deltas."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.store import Store
from viewer_helpers import record_page_errors, running_viewer


# Headless Linux lacks the Mac unaccelerated pointer stream. Emulate only
# pointer lock and relative motion. Keyboard, rendering and saves are real.
LOCK = """
let locked = null;
Object.defineProperty(document, 'pointerLockElement', {get: () => locked});
document.exitPointerLock = () => {
    locked = null;
    document.dispatchEvent(new Event('pointerlockchange'));
};
Element.prototype.requestPointerLock = async function(options) {
    if (!options?.unadjustedMovement || window.denyLock) throw new DOMException('', 'NotAllowedError');
    locked = this;
    document.dispatchEvent(new Event('pointerlockchange'));
};
window.movePencil = ([dx, dy]) => {
    const event = new MouseEvent('mousemove', {bubbles:true});
    Object.defineProperties(event, {movementX:{value:dx}, movementY:{value:dy}});
    locked.dispatchEvent(event);
};
"""


def run(engine):
    from playwright.sync_api import expect
    with tempfile.TemporaryDirectory(prefix="chalkboard-draw-") as tmp:
        root = Path(tmp)
        store = Store(root)
        store.init()
        store.create_board("draw")
        with running_viewer(root, "draw") as server:
            browser = engine.launch()
            page = browser.new_page(viewport=dict(width=1000, height=700))
            errors = record_page_errors(page)
            page.add_init_script(LOCK)
            page.goto(server.url)
            page.set_default_timeout(4000)
            pencil = page.get_by_role("button", name="Draw", exact=True)
            hint = page.locator("#drawing-hint")
            ink = page.locator(".node.stroke .ink")

            def saved(count):
                expect(ink).to_have_count(count)
                expect(page.locator("#save-state")).to_have_text("Saved")
                nodes = store.get_board("draw")["nodes"]
                assert len(nodes) == count
                return nodes

            def move(dx, dy):
                page.evaluate("delta => movePencil(delta)", [dx, dy])

            saved(0)
            expect(hint).to_be_hidden()
            pencil.click()
            expect(hint).to_be_visible()
            expect(hint).to_have_text("Hold space and drag mouse to draw")
            expect(pencil).to_have_attribute("aria-pressed", "true")
            move(-80, -20)
            page.keyboard.press("Space")
            saved(0)
            page.keyboard.down("Space")
            move(120, 0)
            page.keyboard.down("Space")
            move(0, 60)
            assert page.locator("#drawing-surface polyline").evaluate("el => el.points.length") == 3
            page.keyboard.up("Space")
            first, = saved(1)
            assert abs(first["x"] * 24 + 81) < .001 and abs(first["width"] * 24 - 122) < .001
            expect(ink).to_have_css("stroke", "rgb(0, 0, 0)")
            expect(ink).to_have_css("stroke-width", "2px")
            move(60, 0)
            page.keyboard.down("Space")
            move(90, 0)
            page.keyboard.up("Space")
            saved(2)
            page.keyboard.press("Meta+z")
            saved(1)
            page.keyboard.press("Meta+Shift+z")
            saved(2)
            page.keyboard.press("Escape")
            expect(hint).to_be_hidden()
            expect(pencil).to_have_attribute("aria-pressed", "false")
            page.reload()
            saved(2)
            page.mouse.click(460, 330)
            expect(page.locator(".node.stroke.selected")).to_have_count(1)
            page.keyboard.press("Delete")
            saved(1)

            page.evaluate("Chalkboard.zoomAt(2)")
            pencil.click()
            page.keyboard.down("Space")
            move(120, 0)
            page.evaluate("document.exitPointerLock()")
            page.keyboard.up("Space")
            expect(hint).to_be_hidden()
            assert abs(saved(2)[-1]["width"] * 48 - 122) < .001
            page.evaluate("window.denyLock = true")
            pencil.click()
            expect(page.locator("#toast")).to_contain_text("Allow pointer lock")
            expect(page.locator("#drawing-surface")).to_be_hidden()
            expect(pencil).to_have_attribute("aria-pressed", "false")
            # A legacy browser can resolve the request without reading options.
            page.evaluate("""() => {
                Element.prototype.requestPointerLock = async function() { locked = this; };
            }""")
            pencil.click()
            expect(page.locator("#toast")).to_contain_text("Unaccelerated drawing is unavailable")
            assert page.evaluate("document.pointerLockElement === null")
            expect(hint).to_be_hidden()
            assert not errors, errors
            browser.close()
            print(engine.name, "drawing checks passed")


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        for name in sys.argv[1:] or ["chromium", "webkit"]:
            run(getattr(playwright, name))
