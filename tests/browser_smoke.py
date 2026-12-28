"""Optional real-browser acceptance checks, using only disposable source files.

Run from the repository root with a separately installed Playwright environment:
    python tests/browser_smoke.py
This is deliberately excluded from the dependency-free unittest discovery suite.
"""
from __future__ import annotations

import argparse
import base64
from html import escape
from pathlib import Path
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chalkboard.server import ViewerServer
from chalkboard.store import Store


def eventually(check, message="Condition was not met", timeout=8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(0.025)
    raise AssertionError(message)


def run(headed=False, screenshot=None):
    try:
        from playwright.sync_api import sync_playwright, expect
    except ImportError:
        raise SystemExit("Optional browser checks require Playwright. See tests/README.md.")
    with tempfile.TemporaryDirectory(prefix="chalkboard-browser-") as temporary:
        root = Path(temporary)
        source = root / "notes.txt"
        source.write_text("Original source text\n", encoding="utf-8")
        (root / "report.docx").write_bytes(b"unsupported fixture; never edited")
        (root / "folder").mkdir()
        (root / "sample.png").write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/a9sAAAAASUVORK5CYII="))
        store = Store(root)
        store.init()
        store.create_board("browser")
        server = ViewerServer(root, "browser", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        state = lambda: store.get_board("browser")
        node = lambda identifier: next(n for n in state()["nodes"] if n["id"] == identifier)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=not headed, args=["--no-sandbox"])
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                # Enter from a different site, like clicking the link in chat.
                # SameSite=Strict used to drop the new cookie on the redirect.
                page.route('http://preview-link.test/', lambda route: route.fulfill(
                    content_type='text/html', body='<a id="preview-link" href="' + escape(server.url, quote=True) + '">Open</a>'))
                page.goto('http://preview-link.test/')
                page.click('#preview-link')
                expect(page.locator("#save-state")).to_have_text("Saved")
                assert "token=" not in page.url
                assert page.locator(".node").count() == 0
                assert page.locator("#help").is_hidden()

                def saved():
                    expect(page.locator("#save-state")).to_have_text("Saved")

                def locator(identifier):
                    return page.locator(f'.node[data-id="{identifier}"]')

                def drag(element, dx, dy):
                    rectangle = element.bounding_box()
                    x, y = rectangle["x"] + rectangle["width"] / 2, rectangle["y"] + rectangle["height"] / 2
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.mouse.move(x + dx, y + dy, steps=8)
                    page.mouse.up()

                print("Text creation, focus, editing, formatting, drag")
                page.get_by_role("button", name="Add text", exact=True).click()
                page.wait_for_selector('[contenteditable="true"]')
                page.keyboard.insert_text("Prototype notes")
                page.keyboard.press("Enter")
                text_id = eventually(lambda: state()["nodes"] and state()["nodes"][0].get("text") == "Prototype notes" and state()["nodes"][0]["id"])
                saved()
                assert page.locator('[contenteditable="true"]').count() == 0
                expect(locator(text_id)).to_have_css("font-family", "Helvetica, Arial, sans-serif")
                locator(text_id).dblclick()
                page.wait_for_selector('[contenteditable="true"]')
                page.keyboard.insert_text("A note with two lines")
                page.keyboard.press("Shift+Enter")
                page.keyboard.insert_text("Second line")
                page.keyboard.press("Enter")
                eventually(lambda: node(text_id)["text"] == "A note with two lines\nSecond line")
                page.get_by_role("spinbutton", name="Font size").fill("30")
                page.get_by_role("spinbutton", name="Font size").press("Enter")
                eventually(lambda: node(text_id)["font_size"] == 30)
                page.get_by_role("combobox", name="Font family").select_option("Georgia, serif")
                eventually(lambda: node(text_id)["font_family"] == "Georgia, serif")
                page.get_by_role("button", name="Set color #b65e3c", exact=True).click()
                eventually(lambda: node(text_id)["color"] == "#b65e3c")
                saved()
                old_x, old_y = node(text_id)["x"], node(text_id)["y"]
                drag(locator(text_id), -310, -150)
                eventually(lambda: node(text_id)["x"] < old_x - 10)
                assert abs(node(text_id)["x"] - (old_x - 310 / 24)) < 0.02
                assert abs(node(text_id)["y"] - (old_y - 150 / 24)) < 0.02

                print("Full-enclosure marquee and partial-overlap exclusion")
                rectangle = locator(text_id).bounding_box()
                page.mouse.move(rectangle["x"] - 10, rectangle["y"] - 10)
                page.mouse.down()
                page.mouse.move(rectangle["x"] + rectangle["width"] / 2, rectangle["y"] + rectangle["height"] + 10, steps=6)
                page.mouse.up()
                assert page.locator(".node.selected").count() == 0
                page.mouse.move(rectangle["x"] - 10, rectangle["y"] - 10)
                page.mouse.down()
                page.mouse.move(rectangle["x"] + rectangle["width"] + 10, rectangle["y"] + rectangle["height"] + 10, steps=6)
                page.mouse.up()
                assert page.locator(".node.selected").count() == 1

                print("Shapes, grouping, anchored proportional group resize")
                page.get_by_role("button", name="Add rectangle", exact=True).click()
                shape_id = eventually(lambda: next((n["id"] for n in state()["nodes"] if n["type"] == "shape"), None))
                saved()
                locator(shape_id).dblclick()
                page.wait_for_selector('[contenteditable="true"]')
                page.keyboard.insert_text("A shape label")
                page.keyboard.press("Escape")
                eventually(lambda: node(shape_id)["text"] == "A shape label")
                # A single click selects and leaves content uneditable.
                page.mouse.click(1100, 700)
                locator(text_id).click()
                assert page.locator('[contenteditable="true"]').count() == 0
                page.keyboard.press("Control+a")
                assert page.locator(".node.selected").count() == 2
                page.keyboard.press("Control+g")
                eventually(lambda: node(text_id).get("group_id") and node(text_id).get("group_id") == node(shape_id).get("group_id"))
                page.mouse.click(1100, 700)
                locator(shape_id).click()
                assert page.locator(".node.selected").count() == 2
                before = {n["id"]: n for n in state()["nodes"]}
                handle = page.locator('.resize-handle[data-corner="se"]')
                rectangle = handle.bounding_box()
                page.mouse.move(rectangle["x"] + rectangle["width"] / 2, rectangle["y"] + rectangle["height"] / 2)
                page.mouse.down()
                page.mouse.move(rectangle["x"] + 85, rectangle["y"] + 50, steps=8)
                page.mouse.up()
                eventually(lambda: node(shape_id)["width"] > before[shape_id]["width"])
                ratio = node(shape_id)["width"] / before[shape_id]["width"]
                assert abs(node(text_id)["width"] / before[text_id]["width"] - ratio) < 1e-6
                assert abs(node(shape_id)["height"] / before[shape_id]["height"] - ratio) < 1e-6
                anchor_x = min(n["x"] for n in before.values())
                anchor_y = min(n["y"] for n in before.values())
                assert abs(node(shape_id)["x"] - (anchor_x + (before[shape_id]["x"] - anchor_x) * ratio)) < 1e-6
                assert abs(node(shape_id)["y"] - (anchor_y + (before[shape_id]["y"] - anchor_y) * ratio)) < 1e-6
                saved()

                print("Context menu, undo/redo, pan/zoom geometry invariance")
                locator(shape_id).click(button="right")
                page.get_by_role("menuitem", name="Lock scale on all nodes", exact=True).click()
                eventually(lambda: all(n["lock_scale"] for n in state()["nodes"]))
                page.get_by_role("button", name="Undo", exact=True).click()
                eventually(lambda: not any(n["lock_scale"] for n in state()["nodes"]))
                saved()
                page.get_by_role("button", name="Redo", exact=True).click()
                eventually(lambda: all(n["lock_scale"] for n in state()["nodes"]))
                geometry = [(n["id"], n["x"], n["y"], n["width"], n["height"]) for n in state()["nodes"]]
                page.get_by_role("button", name="Zoom in", exact=True).click()
                page.mouse.move(1100, 700)
                page.mouse.wheel(80, 50)
                assert geometry == [(n["id"], n["x"], n["y"], n["width"], n["height"]) for n in state()["nodes"]]
                page.get_by_role("button", name="Fit all nodes", exact=True).click()

                print("Server file picker, read-only previews, collapse/expand, source refresh")
                page.get_by_role("button", name="Add files or folders", exact=True).click()
                page.get_by_role("textbox", name="Folder path", exact=True).fill(str(root))
                page.get_by_role("textbox", name="Folder path", exact=True).press("Enter")
                page.get_by_role("option").filter(has_text="notes.txt").click()
                page.get_by_role("button", name="Add selected", exact=True).click()
                source_id = eventually(lambda: next((n["id"] for n in state()["nodes"] if n.get("source", {}).get("name") == "notes.txt"), None))
                expect(page.locator(".file-preview")).to_have_text("Original source text\n")
                locator(source_id).click(button="right")
                page.get_by_role("menuitem", name="Collapse all node", exact=True).click()
                eventually(lambda: node(source_id)["collapsed"])
                saved()
                locator(source_id).click(button="right")
                page.get_by_role("menuitem", name="Expand all node", exact=True).click()
                eventually(lambda: not node(source_id)["collapsed"])
                source.write_text("Changed outside Chalkboard\n", encoding="utf-8")
                expect(page.locator(".file-preview")).to_have_text("Changed outside Chalkboard\n", timeout=8000)
                source.unlink()
                page.wait_for_selector(f'.node[data-id="{source_id}"].missing', timeout=8000)
                assert "can’t be found" in locator(source_id).inner_text()

                print("Images, presentation-only cropping, folder picker navigation")
                page.get_by_role("button", name="Add files or folders", exact=True).click()
                page.get_by_role("textbox", name="Folder path", exact=True).fill(str(root))
                page.get_by_role("textbox", name="Folder path", exact=True).press("Enter")
                page.get_by_role("option").filter(has_text="sample.png").click()
                page.get_by_role("button", name="Add selected", exact=True).click()
                image_id = eventually(lambda: next((n["id"] for n in state()["nodes"] if n["type"] == "image"), None))
                saved()
                expect(locator(image_id).locator("img")).to_be_visible()
                expect(locator(image_id).locator("img")).to_have_js_property("naturalWidth", 1)
                image_source = (root / "sample.png").read_bytes()
                store.command("browser", {"op": "update", "id": image_id, "changes": {"crop": {"x": .2, "y": .1, "width": .6, "height": .6}}})
                expect(locator(image_id).locator("img")).to_have_css("clip-path", "inset(10% 20% 30%)", timeout=8000)
                assert (root / "sample.png").read_bytes() == image_source
                page.get_by_role("button", name="Add files or folders", exact=True).click()
                page.get_by_role("textbox", name="Folder path", exact=True).fill(str(root / "folder"))
                page.get_by_role("textbox", name="Folder path", exact=True).press("Enter")
                expect(page.locator("#file-list")).to_have_text("This folder is empty.")
                page.get_by_role("button", name="Parent folder", exact=True).click()
                expect(page.get_by_role("textbox", name="Folder path", exact=True)).to_have_value(str(root))
                page.get_by_role("button", name="Close", exact=True).click()

                print("Metadata, external board updates, persistence after reload")
                page.locator("#board-name").click()
                page.get_by_role("textbox", name="Board description", exact=True).fill("A disposable acceptance board")
                page.get_by_role("button", name="Save", exact=True).click()
                eventually(lambda: state()["description"] == "A disposable acceptance board")
                saved()
                new_board = store.command("browser", {"op": "add", "node": {"type": "text", "text": "Added by another client", "x": -15, "y": 8}})
                external_id = new_board["nodes"][-1]["id"]
                page.wait_for_selector(f'.node[data-id="{external_id}"]', timeout=8000)
                page.reload()
                expect(page.locator("#save-state")).to_have_text("Saved")
                assert locator(text_id).inner_text() == "A note with two lines\nSecond line"
                assert locator(shape_id).inner_text() == "A shape label"
                assert locator(external_id).inner_text() == "Added by another client"
                assert (root / "report.docx").read_bytes() == b"unsupported fixture; never edited"
                print("Stale pointer mutation reloads instead of overwriting another client")
                before_conflict = node(external_id)
                rectangle = locator(external_id).bounding_box()
                page.mouse.move(rectangle["x"] + 15, rectangle["y"] + 15)
                page.mouse.down()
                page.mouse.move(rectangle["x"] + 85, rectangle["y"] + 40, steps=6)
                store.command("browser", {"op": "describe", "description": "Changed by another client"})
                page.mouse.up()
                expect(page.locator("#toast")).to_contain_text("changed elsewhere", timeout=8000)
                assert node(external_id)["x"] == before_conflict["x"]
                assert node(external_id)["y"] == before_conflict["y"]
                assert state()["description"] == "Changed by another client"
                assert not errors, f"Browser errors: {errors}"
                if screenshot:
                    page.screenshot(path=str(screenshot))
                browser.close()
                print("Browser acceptance checks passed (isolated temporary board).")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headed", action="store_true", help="Show the browser window")
    parser.add_argument("--screenshot", type=Path, help="Save a final screenshot to this path")
    arguments = parser.parse_args()
    run(headed=arguments.headed, screenshot=arguments.screenshot)
