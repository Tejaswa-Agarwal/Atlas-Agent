"""Exercise inline Hybrid memory editing and guarded deletion on a disposable controller."""
import argparse
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    for theme in ("light", "dark"):
        height = 920 if width == 1440 else 844
        page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme,
                                reduced_motion="reduce")
        errors = []
        page.set_default_timeout(7000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def capture(state):
            page.evaluate("document.fonts.ready")
            if destination:
                folder = destination / theme
                folder.mkdir(exist_ok=True, parents=True)
                page.screenshot(path=folder / f"{state}-{width}.png")

        try:
            sign_in(page, url, token)
            page.evaluate("location.hash='memory'")
            button("Add memory").click()
            page.get_by_role("combobox", name="Kind").select_option("preference")
            content = page.get_by_label("Memory text")
            content.fill("Use concise answers and examples.")
            button("Save memory").click()
            button("Edit").click()
            expect(content).to_have_value("Use concise answers and examples.")
            capture("edit-memory")
            # Reduced viewport simulates loss of height, not a real OS keyboard.
            page.set_viewport_size({"width": width, "height": 390})
            page.emulate_media(forced_colors="active")
            content.fill("Beispiel" * 140)
            content.press("Tab")
            expect(button("Delete this note")).to_be_focused()
            page.keyboard.press("Tab")
            expect(button("Save memory")).to_be_focused()
            expect(button("Save memory")).to_be_in_viewport()
            button("Save memory").press("Enter")
            expect(page.locator(".note-row")).to_contain_text("Beispiel" * 140)
            assert page.locator(".management").evaluate("n=>n.scrollWidth<=n.clientWidth+1")
            page.emulate_media(forced_colors="none")
            page.set_viewport_size({"width": width, "height": height})
            page.reload()
            button("Edit").click()
            expect(content).to_have_value("Beispiel" * 140)
            content.fill("Unsaved draft")
            button("Delete this note").click()
            confirm = page.get_by_role("dialog", name="Delete memory")
            expect(confirm).to_be_visible()
            assert confirm.evaluate("n=>n.matches(':modal')")
            capture("delete-memory")
            page.keyboard.press("Escape")
            expect(content).to_have_value("Unsaved draft")
            expect(button("Delete this note")).to_be_focused()
            button("Delete this note").click()
            button("Cancel").click()
            expect(content).to_have_value("Unsaved draft")
            button("Delete this note").click()
            button("Delete note").click()
            expect(page.get_by_text("No memories yet")).to_be_visible()
            assert not errors, errors
            print(width, theme, "memory lifecycle passed", flush=True)
        finally:
            page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    destination = parser.parse_args().screenshots
    fixture.exercise = exercise
    fixture.browser_check((390, 1440))
