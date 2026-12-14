"""Check scoped chat search, private restoration and drafts on disposable Atlas."""
import argparse
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    for mode in ("light", "dark"):
        page = browser.new_page(viewport={"width":width, "height":844 if width == 390 else 920},
                                reduced_motion="reduce", color_scheme=mode)
        page.set_default_timeout(7000)
        name = f"Launch brief {width} {mode}"
        headers = {"Authorization": "Bearer " + token}

        def create(title, project=None):
            result = page.request.post(url + "/v1/conversations", headers=headers,
                                       data={"name":title, "project_id":project})
            assert result.ok
            return result.json()["id"]

        def capture(key):
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(250)
            if destination:
                folder=destination / mode
                folder.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=folder / f"{key}-{width}.png")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        archived = create("Reader feedback")
        path = url + "/v1/conversations/" + archived
        assert page.request.put(path, headers=headers, data={
            "confirm":True, "archived":True, "name":"Reader feedback"}).ok
        create(name)
        pid=page.request.post(url+"/v1/projects", headers=headers,
                              data={"name": name, "confirm":True}).json()["id"]
        create("Shared launch", pid)
        sign_in(page, url, token)
        draft = page.get_by_label("Message",exact=True)
        draft.fill("Keep this private draft")
        menu = page.get_by_role("button", name="Open navigation")
        sidebar = page.get_by_role("region", name="Chat history")
        if width == 390:
            menu.click()
            expect(sidebar.get_by_role("link", name=name)).to_be_visible()
            capture("drawer")
            print("History bounds", sidebar.locator(".chat-history__list").bounding_box(), flush=True)
        sidebar.get_by_role("button", name="Search chats").click()
        if width == 390:
            sidebar.get_by_role("searchbox").fill(name)
            expect(sidebar.get_by_role("status")).to_contain_text("1 result")
            capture("quick-search")
            sidebar.get_by_role("button",name="Conversation history").click()
        view=page.get_by_role("region",name="Conversation browser")
        scope=view.get_by_label("Chat history scope")
        scope.select_option(pid)
        expect(view.get_by_role("link", name="Shared launch")).to_be_visible()
        expect(view.get_by_role("link",name=name)).to_have_count(0)
        scope.select_option("")
        view.get_by_role("searchbox").fill("Launch")
        expect(view.get_by_role("link",name=name)).to_be_visible()
        capture("history")
        view.get_by_role("button",name="Archived chats").click()
        expect(view.get_by_role("link",name="Reader feedback")).to_be_visible()
        capture("archive")
        view.get_by_role("button",name="Back to history").click()
        if width == 1440:
            page.locator(".atlas-rail").get_by_role("link", name="Chat", exact=True).click()
        else:
            view.get_by_role("button",name="Back",exact=True).click()
        expect(draft).to_have_value("Keep this private draft")
        if width == 390:
            menu.click()
        sidebar.get_by_role("button",name="Archived chats").click()
        view.get_by_role("button",name="Restore Reader feedback").click()
        expect(page.locator(".session-name")).to_have_text("Reader feedback")
        expect(draft).to_have_value("")
        assert not page.request.get(path,headers=headers).json()["archived"]
        page.close()
        print(width, mode, "passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    destination=parser.parse_args().screenshots
    fixture.exercise=exercise
    fixture.browser_check((390,1440))
