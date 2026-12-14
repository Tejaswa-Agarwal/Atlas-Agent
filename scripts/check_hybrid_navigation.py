"""Check Hybrid breakpoints, long histories, focus and browser navigation."""
from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
    try:
        for n in range(51):
            response = page.request.post(url + "/v1/conversations",
                                         headers={"Authorization": "Bearer " + token},
                                         data={"name": f"Project planning and decisions {n}"})
            assert response.ok, response.status
        requests = []
        page.on("request", lambda request: requests.append(request.resource_type))
        sign_in(page, url, token)
        message = page.get_by_label("Message", exact=True)
        message.fill("Keep this draft")
        for width, height in [(320, 640), (360, 800), (390, 844), (768, 1024), (1024, 768),
                              (1199, 844), (1200, 920), (1440, 920), (844, 390)]:
            page.set_viewport_size({"width": width, "height": height})
            rail = page.locator(".atlas-rail")
            if width >= 768:
                expect(rail).to_be_visible()
                expect(rail).to_have_css("width", "64px")
            else:
                expect(rail).to_be_hidden()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            if width < 1200:
                trigger = page.get_by_role("button", name="Open navigation")
                trigger.click()
                close = page.get_by_role("button", name="Close navigation", exact=True)
                expect(close).to_be_focused()
            history = page.locator(".chat-history__list")
            expect(history.locator(".recent-chat")).to_have_count(50)
            if height >= 640:
                assert history.evaluate("n=>n.clientHeight>0 && n.scrollHeight>n.clientHeight")
                history.evaluate("n=>n.scrollTop=n.scrollHeight")
                expect(history.get_by_role("button", name="Next")).to_be_in_viewport()
            if width < 1200:
                footer = page.locator(".drawer-account")
                expect(footer).to_be_in_viewport()
                page.keyboard.press("Escape")
                expect(trigger).to_be_focused()
                page.wait_for_function("!history.state?.atlasDrawer")
                trigger.click()
                expect(close).to_be_focused()
                page.go_back()
                expect(trigger).to_be_focused()
            expect(message).to_have_value("Keep this draft")
            print(width, height, "passed", flush=True)
        print("Browser requests from sign-in through navigation", len(requests))
    finally:
        page.close()


if __name__ == "__main__":
    fixture.exercise = exercise
    fixture.browser_check((390,), measure=True)
