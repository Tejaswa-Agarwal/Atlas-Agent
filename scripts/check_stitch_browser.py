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
        def capture(screen):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (screen, width)
            if screenshots:
                page.screenshot(path=screenshots / f"{screen}-{width}.png")
        capture("access")
        page.get_by_label("Access method").select_option("token")
        page.get_by_label("Bearer token", exact=True).fill(token)
        page.get_by_role("button", name="Continue").click()
        expect(page.get_by_role("heading", name="How can Atlas help today?")).to_be_visible()
        capture("chat-empty")
        page.get_by_role("button", name="New conversation").click()
        page.get_by_label("Conversation name").fill(f"Verification {width}")
        page.get_by_role("button", name="Create conversation").click()
        expect(page.locator(".session-name")).to_have_text(f"Verification {width}")
        page.get_by_label("Message", exact=True).fill("Confirm the preview works.")
        page.get_by_role("button", name="Send message").click()
        expect(page.locator(".markdown strong")).to_have_text("Received")
        expect(page.get_by_role("button", name="Stop generation")).to_have_count(0)
        capture("chat-active")
        if width == 390:
            page.get_by_label("Inference route").select_option(label="openrouter/free")
            expect(page.get_by_label("Inference route")).to_have_value('["openrouter","openrouter/free"]')
            page.get_by_label("Message", exact=True).fill("Stop this run")
            page.get_by_role("button", name="Send message").click()
            page.get_by_role("button", name="Stop generation").click()
            expect(page.get_by_text("Generation cancelled")).to_be_visible()
        page.get_by_role("button", name="Conversation settings").click()
        page.get_by_role("dialog").get_by_label("Conversation name").fill(f"Verification {width} updated")
        page.get_by_role("button", name="Save conversation").click()
        expect(page.locator(".session-name")).to_have_text(f"Verification {width} updated")
        page.get_by_role("button", name="Execution inspector").click()
        expect(page.get_by_role("heading", name="Execution inspector")).to_be_visible()
        capture("execution")
        page.get_by_role("button", name="Close", exact=True).click()
        page.get_by_role("button", name="History", exact=True).click()
        page.get_by_label("Search names and messages").fill(f"Verification {width}")
        expect(page.get_by_role("button", name=f"Verification {width} updated")).to_be_visible()
        page.get_by_role("dialog", name="Conversations").get_by_role("button", name="Close", exact=True).click()
        page.get_by_role("button", name="Account settings").click()
        page.get_by_role("button", name="light", exact=True).click()
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
        capture("account")
        page.get_by_role("button", name="dark", exact=True).click()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        page.get_by_role("button", name="Model Providers").click()
        expect(page.get_by_role("heading", name="Model Providers")).to_be_visible()
        expect(page.get_by_role("button", name="Configure").first).to_be_visible()
        page.get_by_role("button", name="Configure").first.click()
        expect(page.get_by_label("Model", exact=True)).to_be_visible()
        page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
        capture("providers")
        page.evaluate("location.hash = 'projects'")
        page.get_by_role("button", name="New project").click()
        page.get_by_label("Project name").fill(f"Project {width}")
        page.get_by_role("button", name="Create project").click()
        expect(page.get_by_role("heading", name=f"Project {width}")).to_be_visible()
        capture("projects")
        page.get_by_role("button", name="Open workspace").click()
        expect(page.get_by_role("heading", name="How can Atlas help today?")).to_be_visible()
        page.evaluate("location.hash = 'files'")
        page.get_by_role("button", name="New file").click()
        page.get_by_label("Filename").fill(f"test-{width}.txt")
        page.get_by_label("File contents").fill("Verified Atlas workspace file.")
        page.get_by_role("button", name="Save file").click()
        expect(page.locator(".file-content")).to_have_text("Verified Atlas workspace file.")
        capture("files")
        page.evaluate("location.hash = 'memory'")
        page.get_by_role("button", name="New memory").click()
        page.get_by_label("Memory text").fill(f"Memory at {width} pixels")
        page.get_by_role("button", name="Save memory").click()
        expect(page.get_by_text(f"Memory at {width} pixels", exact=True)).to_be_visible()
        capture("memory")
        page.evaluate("location.hash = 'automations'")
        page.get_by_role("button", name="New schedule").click()
        page.get_by_label("Task", exact=True).fill("Check a scheduled task.")
        page.get_by_label("Interval in seconds").fill("90")
        page.get_by_label("First run (optional)").fill("2090-01-01T12:00")
        page.get_by_role("button", name="Create schedule").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(page.get_by_text("Every 90 seconds").first).to_be_visible()
        capture("automations")
        for route, title, evidence in (
            ("agents", "Agent Configuration", "Persistent personality and instructions are unavailable."),
            ("tools", "Tools, Skills & Approvals", "No pending approvals."),
            ("integrations", "Integrations & Connectors", "Discord"),
            ("infrastructure", "Infrastructure", "Host resource telemetry is unavailable."),
        ):
            page.evaluate("(route) => location.hash = route", route)
            expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
            expect(page.get_by_text(evidence, exact=True).first).to_be_visible()
            capture(route)
        page.evaluate("location.hash = 'team'")
        page.get_by_role("button", name="Invite teammate").click()
        page.get_by_label("Name", exact=True).fill(f"Member {width}")
        page.get_by_role("button", name="Create invitation").click()
        expect(page.get_by_label("Invitation link")).to_be_visible()
        page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
        expect(page.get_by_text(f"Member {width}", exact=True)).to_be_visible()
        capture("team")
        page.get_by_role("button", name="Account settings").click()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("heading", name="Sign in to Atlas")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert not errors, errors
        page.close()
        print(f"{width}px · access, chat, history, theme, providers, projects, files, logout", flush=True)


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
