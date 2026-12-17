"""Exercise real Atlas file approvals in the Stitch client using mock inference."""
import argparse
import json
import os
from pathlib import Path
import tempfile

import check_chat_browser as fixture


def serve(fd):
    import httpx
    from pydantic import SecretStr
    import uvicorn
    from app.config import ProviderConfig, Settings
    from app.main import create_app

    def transport(request):
        body = json.loads(request.content)
        last = body["messages"][-1]
        if last["role"] == "tool":
            delta = {"content": "Workspace change proposed."}
            finish = "stop"
        else:
            replace = last["content"] == "Update the sample file"
            args = {"name": "sample.txt" if replace else "declined.txt",
                    "content": "Revised workspace text." if replace else "Discard this change.",
                    "replace_existing": True}
            delta = {"tool_calls": [{"index": 0, "id": "test-write",
                                    "function": {"name": "file_write", "arguments": json.dumps(args)}}]}
            finish = "tool_calls"
        frame = {"choices": [{"delta": delta, "finish_reason": finish}]}
        return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\ndata: [DONE]\n\n")

    with tempfile.TemporaryDirectory(prefix="atlas-approval-fixture-") as directory:
        config = Settings(SecretStr(os.environ["ATLAS_BROWSER_TEST_TOKEN"]), Path(directory) / "atlas.sqlite3",
                          (ProviderConfig("openrouter", "https://offline.invalid", "openrouter/free", SecretStr("fixture")),))
        uvicorn.run(create_app(config, httpx.MockTransport(transport)), fd=fd, log_level="warning")


def exercise(browser, url, token, width):
    from playwright.sync_api import expect
    page = browser.new_page(viewport={"width": width, "height": 844 if width==390 else 920}, color_scheme="dark")
    page.set_default_timeout(10000)
    owner_auth = {"Authorization": "Bearer " + token}
    path = url + "/v1/workspace/sample.txt"
    existing = page.request.get(path, headers=owner_auth)
    seed = page.request.put(path, headers=owner_auth, data={
        "content": "Original workspace text.", "confirm": True,
        "original": existing.json()["content"] if existing.ok else None,
    })
    assert seed.ok
    denied_path = url + "/v1/workspace/declined.txt"
    before = page.request.get(denied_path, headers=owner_auth)
    assert page.request.put(denied_path, headers=owner_auth, data={
        "content": "Keep this text.", "confirm": True,
        "original": before.json()["content"] if before.ok else None,
    }).ok
    outsider = page.request.post(url + "/v1/users", headers=owner_auth,
                                 data={"name": f"Other member {width}", "role": "member", "confirm": True})
    assert outsider.ok
    outsider_auth = {"Authorization": "Bearer " + outsider.json()["token"]}

    page.goto(url + "/dashboard/next/")
    page.get_by_role("button", name="Other sign-in options").click()
    page.get_by_role("button", name="Use a bearer token").click()
    page.get_by_label("Bearer token", exact=True).fill(token)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()

    conversation = page.request.post(url + "/v1/conversations", headers=owner_auth,
                                     data={"name": f"Approval verification {width}"}).json()
    chat_route = "chat?thread=" + conversation["id"]
    page.evaluate("(route) => location.hash = route", chat_route)
    expect(page.locator(".session-name")).to_have_text(f"Approval verification {width}")

    for approve in (True, False):
        prompt = "Update the sample file" if approve else "Update the second file"
        page.get_by_role("textbox", name="Message", exact=True).fill(prompt)
        page.get_by_role("button", name="Send message").click()
        expect(page.get_by_text(prompt, exact=True).last).to_be_visible()
        expect(page.get_by_role("region", name="Task approval")).to_be_visible()
        page.get_by_role("link", name="Pending actions", exact=True).click()
        page.reload()
        name = "sample.txt" if approve else "declined.txt"
        request = page.get_by_role("button", name=name, exact=False)
        expect(request).to_be_visible()
        if screenshots and approve:
            for theme in ("light","dark"):
                page.emulate_media(color_scheme=theme, reduced_motion="reduce")
                folder = screenshots / theme
                folder.mkdir(parents=True, exist_ok=True)
                page.wait_for_timeout(250)
                page.screenshot(path=folder / f"tools-{width}.png")
        request.click()
        expect(page.get_by_text("Original workspace text." if approve else "Keep this text.", exact=True)).to_be_visible()
        expect(page.get_by_text("Revised workspace text." if approve else "Discard this change.", exact=True)).to_be_visible()
        if screenshots and approve:
            page.screenshot(path=screenshots / f"approval-{width}.png")

        pending = page.request.get(url + "/v1/write-proposals", headers=owner_auth).json()
        proposal = next(item for item in pending if item["name"] == name)
        forbidden = page.request.post(url + "/v1/write-proposals/" + proposal["id"] + "/decision",
                                      headers=outsider_auth, data={"approve": True, "confirm": True})
        assert forbidden.status == 404
        page.get_by_role("button", name="Approve" if approve else "Reject", exact=True).click()
        page.get_by_role("button", name="Apply change" if approve else "Reject proposal", exact=True).click()
        expect(page.get_by_text("Workspace change applied." if approve else "Proposal rejected.", exact=True)).to_be_visible()
        file = page.request.get(url + "/v1/workspace/" + name, headers=owner_auth)
        if approve:
            assert file.ok and file.json()["content"] == "Revised workspace text."
        else:
            assert file.ok and file.json()["content"] == "Keep this text."
        page.get_by_role("link", name="Back to chat", exact=True).click()
        expect(page.locator(".session-name")).to_have_text(f"Approval verification {width}")

        expect(page.get_by_role("region", name="Task approval")).to_have_count(0)
        expect(page.get_by_role("button", name="Stop generation")).to_have_count(0)

    if width <= 1100:
        page.get_by_role("button", name="Open navigation").click()
    page.get_by_role("button", name="Account settings").click()
    expect(page.get_by_role("heading", name="Account Settings")).to_be_visible()
    if screenshots:
        page.screenshot(path=screenshots / f"account-{width}.png")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.close()
    print(f"{width}px · approval, rejection, cross-account denial, account layout", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    screenshots = args.screenshots
    if args.serve is not None:
        serve(args.serve)
    else:
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
        fixture.__file__ = str(Path(__file__).resolve())
        fixture.exercise = exercise
        fixture.browser_check((1440,390))
