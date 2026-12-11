"""Verify changed Atlas workspace navigation on a disposable controller."""
from playwright.sync_api import expect

import check_chat_browser as fixture


def sign_in(page, url, token):
    page.goto(url + "/dashboard/")
    page.get_by_label("Access method").select_option("token")
    page.get_by_label("Bearer token", exact=True).fill(token)
    page.get_by_role("button", name="Continue").click()
    expect(page.get_by_role("heading", name="Start a conversation")).to_be_visible()


def exercise(browser, url, token, width):
    page = browser.new_page(viewport={"width":width,"height":850})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        sign_in(page,url,token)
        page.get_by_role("button", name="Open command palette").click()
        search = page.get_by_label("Find a page")
        search.fill("no such destination")
        expect(page.get_by_text("No matching pages.")).to_be_visible()
        search.fill("MCP")
        expect(page.get_by_role("option", name="Integrations", exact=False)).to_be_visible()
        search.press("Enter")
        expect(page.get_by_role("heading", name="Integrations & Connectors")).to_be_visible()
        page.keyboard.press("Control+k")
        search.fill("settings")
        expect(page.get_by_role("option", name="Settings Change appearance or sign out")).to_have_attribute("aria-selected","true")
        search.press("ArrowDown")
        expect(page.get_by_role("option", name="Assistant Settings", exact=False)).to_have_attribute("aria-selected","true")
        search.press("ArrowUp")
        search.press("Enter")
        expect(page.get_by_role("heading", name="Account Settings")).to_be_visible()

        member = page.request.post(url + "/v1/users", headers={"Authorization":"Bearer "+token},
                                   data={"name":f"Workspace member {width}","confirm":True}).json()
        member_page = browser.new_page(viewport={"width":width,"height":850})
        try:
            sign_in(member_page,url,member["token"])
            if width < 1100:
                member_page.get_by_role("button", name="Open navigation").click()
            expect(member_page.get_by_role("button", name="Administration")).to_have_count(0)
            if width < 1100:
                member_page.keyboard.press("Escape")
            member_page.get_by_role("button", name="Open command palette").click()
            search = member_page.get_by_label("Find a page")
            search.fill("Discord")
            expect(member_page.get_by_text("No matching pages.")).to_be_visible()
            search.fill("account appearance")
            expect(member_page.get_by_role("option", name="Settings", exact=False)).to_be_visible()
            member_page.keyboard.press("Escape")
            member_page.evaluate("location.hash = 'providers'")
            expect(member_page.get_by_role("heading", name="Page unavailable")).to_be_visible()
        finally:
            member_page.close()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors,errors
        print(f"{width}px passed role-aware navigation, search, keyboard selection and deep links",flush=True)
    finally:
        page.close()


if __name__ == "__main__":
    fixture.exercise = exercise
    fixture.browser_check()
