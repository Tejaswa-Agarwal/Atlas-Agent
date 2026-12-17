"""Qualify route and skill editors using the disposable provider catalog."""
import os
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    for theme in ("light", "dark"):
        page = browser.new_page(viewport={"width": width, "height": 844 if width == 390 else 920},
                                color_scheme=theme, reduced_motion="reduce")
        page.set_default_timeout(6000)

        def capture(name):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if os.getenv("PICKER_IMAGES"):
                folder = Path(os.environ["PICKER_IMAGES"]) / theme
                folder.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=folder / f"{name}-{width}.png")

        try:
            result = page.request.post(url + "/v1/conversations", headers={"Authorization": "Bearer " + token},
                                       data={"name": f"Research {theme} {width}"})
            assert result.ok
            sign_in(page, url, token)
            page.evaluate("id => {location.hash = 'chat?thread=' + id}", result.json()["id"])
            route = page.get_by_label("Inference route")
            expect(route.locator('option[value="custom"]')).to_have_count(1)
            message = page.get_by_label("Message", exact=True)
            message.fill("Keep this draft")
            page.get_by_role("button", name="Browse models").click()
            dialog = page.get_by_role("dialog", name="Choose model")
            expect(dialog.get_by_role("button", name="example/vision:free")).to_be_visible()
            capture("choose-model")
            dialog.get_by_label("Search models").fill("vision")
            dialog.get_by_role("button", name="example/vision:free").click()
            expect(route).to_have_value('["openrouter","example/vision:free"]')
            page.get_by_role("button", name="Browse models").click()
            dialog.get_by_role("button", name="Use automatic").click()
            expect(route).to_have_value('["",""]')
            route.select_option(value="custom")
            expect(page.get_by_label("Model identifier")).to_be_visible()
            capture("custom-model")
            page.get_by_label("Model identifier").fill("example/test:free")
            page.get_by_role("button", name="Use model").click()
            expect(route).to_have_value('["openrouter","example/test:free"]')
            page.get_by_role("button", name="Chat options").click()
            choose = page.get_by_role("button", name="Choose a skill")
            expect(choose).to_be_visible()
            capture("tool-preferences")
            choose.click()
            skills = page.get_by_role("dialog", name="Choose skill")
            choices = skills.locator(".chat-model-choice")
            expect(choices.nth(1)).to_be_visible()
            capture("choose-skill")
            choices.nth(1).click()
            expect(choices.nth(1)).to_have_attribute("aria-pressed", "true")
            skills.get_by_role("button", name="Done").click()
            expect(message).to_have_value("Keep this draft")
            expect(page.get_by_role("button", name="Chat options")).to_have_attribute("aria-pressed", "true")
            attachments = page.get_by_role("button", name="Attachments", exact=True)
            attachments.click()
            page.get_by_label("Attach file", exact=True).set_input_files({
                "name": "Reader survey.csv", "mimeType": "text/csv", "buffer": b"answer,count\nyes,3\n"})
            attachments.click()
            remove = page.get_by_role("dialog", name="Attachments").get_by_role("button", name="Remove attachment")
            expect(remove).to_be_visible()
            capture("attachments")
            remove.click()
            expect(message).to_have_value("Keep this draft")
            expect(page.get_by_role("button", name="Save to chat")).to_have_count(0)
            saved = page.request.post(url + "/v1/library?name=brief.csv",
                                      headers={"Authorization": "Bearer " + token,
                                               "Content-Type": "application/octet-stream"}, data=b"year,count\n2026,1\n")
            assert saved.ok, saved.status
            attachments.click()
            page.get_by_role("button", name="Browse personal files").click()
            page.get_by_role("button", name="brief.csv").first.click()
            expect(page.get_by_role("button", name="Save to chat")).to_be_visible()
            expect(message).to_have_value("Keep this draft")
            page.get_by_role("button", name="Remove attachment").click()
            settings = page.get_by_role("button", name="Conversation settings")
            settings.click()
            expect(page.get_by_label("Title", exact=True)).to_be_visible()
            capture("conversation-settings")
            page.get_by_role("button", name="Clear or delete").click()
            capture("delete-conversation")
            page.get_by_role("button", name="Cancel").click()
            expect(message).to_have_value("Keep this draft")
            print(width, theme, "passed", flush=True)
        finally:
            page.close()


if __name__ == "__main__":
    fixture.exercise = exercise
    fixture.browser_check((1440, 390))
