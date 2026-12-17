"""Check mobile drawer route selection and member isolation on a disposable controller."""
import os
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in

ROUTES = {
    "projects": "Projects", "files": "Files", "automations": "Automations",
    "account?section=preferences": "Settings", "administration": "Administration",
    "providers": "Providers", "chat": "New chat",
}


def exercise(browser, url, token, width):
    for theme in ("light", "dark"):
        for member in (False, True):
            page = browser.new_page(viewport={"width": width, "height": 844},
                                    color_scheme=theme, reduced_motion="reduce")
            try:
                credential = token
                if member:
                    account = page.request.post(url + "/v1/users", headers={"Authorization": "Bearer " + token},
                                                data={"name": "Reader " + theme, "role": "member", "confirm": True})
                    assert account.ok
                    credential = account.json()["token"]
                titles = ("Review slides", "Compare hosting plans", "Project notes", "Weekly summary", "Launch brief")
                if member or theme == "light":
                    for title in titles:
                        result = page.request.post(url + "/v1/conversations",
                                                   headers={"Authorization": "Bearer " + credential},
                                                   data={"name": title})
                        assert result.ok
                        thread = result.json()["id"]
                sign_in(page, url, credential)
                trigger = page.get_by_role("button", name="Open navigation")
                drawer = page.get_by_role("dialog", name="Navigation")
                for route, name in ROUTES.items():
                    if member and name in ("Administration", "Providers"):
                        continue
                    if member and route == "chat":
                        route, name = "chat?thread=" + thread, "Launch brief"
                    page.evaluate("route => {location.hash = route}", route)
                    expect(page.locator(".view")).to_have_attribute("data-screen", route.split("?")[0])
                    trigger.click()
                    selected = drawer.locator('[aria-current="page"]:visible')
                    expect(selected).to_have_count(1)
                    expect(selected).to_have_accessible_name("Administration" if name == "Providers" else name)
                    expect(selected).to_be_in_viewport()
                    expect(drawer.get_by_role("button", name="Administration")).to_have_count(0 if member else 1)
                    assert drawer.evaluate("e => e.scrollWidth <= e.clientWidth")
                    expect(drawer.locator(".recent-chat")).to_have_count(len(titles))
                    if os.getenv("DRAWER_IMAGES") and (not member or name == "Launch brief"):
                        folder = Path(os.environ["DRAWER_IMAGES"]) / theme
                        folder.mkdir(parents=True, exist_ok=True)
                        key = "member" if member else route.split("?")[0]
                        page.screenshot(path=folder / f"drawer-{key}-{width}.png")
                    page.keyboard.press("Escape")
                    expect(trigger).to_be_focused()
                    page.wait_for_function("!history.state?.atlasDrawer")
                trigger.click()
                drawer.get_by_role("button", name="Account options").click()
                settings = drawer.get_by_role("button", name="Account settings")
                expect(settings).to_be_focused()
                expect(drawer.get_by_text("Personal account")).to_be_visible()
                if os.getenv("DRAWER_IMAGES") and not member:
                    page.screenshot(path=folder / f"drawer-profile-{width}.png")
                settings.click()
                expect(drawer).to_be_hidden()
                expect(page.locator(".view")).to_have_attribute("data-screen", "account")
                print(theme, "member" if member else "owner", "passed", flush=True)
            finally:
                page.close()


if __name__ == "__main__":
    fixture.exercise = exercise
    fixture.browser_check((390,))
