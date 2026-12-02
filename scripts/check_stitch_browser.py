"""Check the staged Stitch console against a disposable Atlas controller."""
import argparse
from pathlib import Path

from playwright.sync_api import expect
import check_chat_browser as fixture

WIDTHS = (360, 390, 430, 768, 1024, 1440, 1920)


def exercise(browser, url, token, _):
    for width in WIDTHS:
        page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme="dark")
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/dashboard/next/")
        expect(page.get_by_role("heading", name="Sign in to Atlas")).to_be_visible()
        if screenshots:
            page.screenshot(path=screenshots / f"access-{width}.png")
        page.get_by_label("Access method").select_option("token")
        page.get_by_label("Bearer token", exact=True).fill(token)
        page.get_by_role("button", name="Continue").click()
        expect(page.get_by_role("heading", name="How can Atlas help today?")).to_be_visible()
        if screenshots:
            page.screenshot(path=screenshots / f"chat-empty-{width}.png")
        page.get_by_role("button", name="New conversation").click()
        page.get_by_label("Conversation name").fill(f"Verification {width}")
        page.get_by_role("button", name="Create conversation").click()
        expect(page.locator(".session-name")).to_have_text(f"Verification {width}")
        page.get_by_label("Message", exact=True).fill("Confirm the preview works.")
        page.get_by_role("button", name="Send message").click()
        expect(page.locator(".markdown strong")).to_have_text("Received")
        expect(page.get_by_role("button", name="Stop generation")).to_have_count(0)
        if screenshots:
            page.screenshot(path=screenshots / f"chat-active-{width}.png")
        page.get_by_role("button", name="Execution inspector").click()
        expect(page.get_by_role("heading", name="Execution inspector")).to_be_visible()
        page.get_by_role("button", name="Close", exact=True).click()
        page.get_by_role("button", name="History", exact=True).click()
        page.get_by_label("Search names and messages").fill(f"Verification {width}")
        expect(page.get_by_role("button", name=f"Verification {width}")).to_be_visible()
        page.get_by_role("dialog", name="Conversations").get_by_role("button", name="Close", exact=True).click()
        page.get_by_role("button", name="Account settings").click()
        page.get_by_role("button", name="light", exact=True).click()
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
        if screenshots:
            page.screenshot(path=screenshots / f"account-{width}.png")
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("heading", name="Sign in to Atlas")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert not errors, errors
        page.close()
        print(f"{width}px · login, chat, execution details, history, theme, logout", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    screenshots = args.screenshots
    if screenshots:
        screenshots.mkdir(parents=True, exist_ok=True)

    # The shared smoke runner starts the FastAPI fixture and calls the viewport hook.
    ran = False
    def run_once(*args):
        global ran
        if not ran:
            ran = True
            exercise(*args)
    fixture.exercise = run_once
    fixture.browser_check()
