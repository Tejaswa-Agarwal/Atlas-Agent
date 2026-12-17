"""Check first-message failure and cancellation without automatic replay."""
import argparse
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    page = browser.new_page(viewport={"width": width, "height": 920 if width == 1440 else 844},
                            color_scheme="light", reduced_motion="reduce")
    page.set_default_timeout(9000)
    errors = []
    submissions = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: submissions.append(r.url) if r.url == url+"/v1/runs" and r.method == "POST" else None)

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def capture(state):
        for theme in ("light", "dark"):
            page.emulate_media(color_scheme=theme)
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(250)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            expect(message).to_be_in_viewport()
            if destination:
                folder = destination/theme
                folder.mkdir(exist_ok=True, parents=True)
                page.screenshot(path=folder/f"{state}-{width}.png")

    try:
        sign_in(page,url,token)
        message = page.get_by_label("Message", exact=True)
        message.fill("Stop this run")
        button("Send message").click()
        expect(page.locator(".chat-bubble.streaming .markdown")).to_have_text("Received", use_inner_text=True)
        capture("streaming")
        button("Stop generation").click()
        expect(page.get_by_text("Generation cancelled", exact=True)).to_be_visible()
        expect(button("Restore draft")).to_be_visible()
        capture("stopped")
        page.get_by_text("Execution details",exact=True).click()
        expect(page.get_by_role("heading", name="Partial response")).to_be_visible()
        button("Restore draft").click()
        expect(message).to_have_value("Stop this run")
        expect(message).to_be_focused()
        assert len(submissions)==1
        page.get_by_label("Inference route").select_option(label="openrouter/free")
        expect(page.get_by_label("Inference route")).to_have_value('["openrouter","openrouter/free"]')
        message.fill("Trigger fixture rate limit")
        button("Send message").click()
        expect(page.get_by_text("Provider rate limit reached",exact=True)).to_be_visible(timeout=20000)
        expect(button("Restore draft")).to_be_visible()
        capture("response-error")
        message.fill("A newer draft")
        expect(button("Restore draft")).to_have_count(0)
        message.fill("")
        button("Restore draft").click()
        expect(message).to_have_value("Trigger fixture rate limit")
        page.reload()
        expect(page.get_by_text("Provider rate limit reached",exact=True)).to_be_visible()
        expect(button("Restore draft")).to_have_count(0)
        expect(message).to_have_value("")
        assert len(submissions)==2 and not errors, (submissions,errors)
        print(width, "stream, cancellation, partial output, rate limit and local recovery passed", flush=True)
    finally:
        page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots",type=Path)
    destination = parser.parse_args().screenshots
    fixture.exercise = exercise
    # Separate controllers keep the intentional provider cooldown local to each viewport.
    for viewport in (390,1440):
        fixture.browser_check((viewport,))
