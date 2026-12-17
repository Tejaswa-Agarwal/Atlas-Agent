"""Check a member's restricted deep link without requesting operator data."""
import os
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    for theme in ("light", "dark"):
        page = browser.new_page(viewport={"width": width, "height": 844 if width == 390 else 920},
                                color_scheme=theme, reduced_motion="reduce")
        try:
            result = page.request.post(url + "/v1/users", headers={"Authorization": "Bearer " + token},
                                       data={"name": f"Reader {theme} {width}", "role": "member", "confirm": True})
            assert result.ok
            sign_in(page, url, result.json()["token"])
            restricted = []
            page.on("request", lambda r: restricted.append(r.method) if any(path in r.url for path in ("/v1/provider-setup", "/v1/admin/overview")) else None)
            page.evaluate("location.hash = 'providers'")
            expect(page.get_by_role("heading", name="Access denied")).to_be_visible()
            expect(page.locator('a[href="#providers"]')).to_have_count(0)
            back = page.get_by_role("button", name="Back to chat", exact=True)
            expect(back).to_be_in_viewport()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if os.getenv("DENIED_IMAGES"):
                folder = Path(os.environ["DENIED_IMAGES"]) / theme
                folder.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=folder / f"denied-{width}.png")
            back.click()
            expect(page.locator('[data-screen="chat"]')).to_be_visible()
            page.evaluate("location.hash = 'unknown-page'")
            expect(page.get_by_role("heading", name="Page unavailable")).to_be_visible()
            assert not restricted
            print(width, theme, "passed", flush=True)
        finally:
            page.close()


if __name__ == "__main__":
    fixture.exercise = exercise
    fixture.browser_check((1440, 390))
