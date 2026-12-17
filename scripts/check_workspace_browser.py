"""Verify changed Atlas workspace navigation on a disposable controller."""
import os

from playwright.sync_api import expect

import check_chat_browser as fixture


def sign_in(page, url, token, *, viewer=False):
    page.goto(url + "/dashboard/")
    page.get_by_role("button", name="Other sign-in options").click()
    page.get_by_role("button", name="Use a bearer token").click()
    page.get_by_label("Bearer token", exact=True).fill(token)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="No messages yet" if viewer else "What can I help with?")).to_be_visible()



def verify_transcript(page):
    message = page.get_by_label("Message", exact=True)
    message.fill("\n\n".join(f"Transcript history paragraph {number}." for number in range(1,42)))
    page.get_by_role("button", name="Send message").click()
    expect(page.get_by_text("Transcript history paragraph 41.", exact=True).last).to_be_visible()
    expect(page.get_by_role("button", name="Send message")).to_be_visible()
    message.fill("Follow the live transcript")
    page.get_by_role("button", name="Send message").click()
    expect(page.get_by_text("First live paragraph.", exact=True)).to_be_visible()
    transcript = page.get_by_role("region", name="Conversation transcript")
    transcript.evaluate("node => {node.scrollTop = 0;}")
    jump = page.get_by_role("button",name="Jump to latest")
    expect(jump).to_be_visible()
    expect(page.get_by_text("New streaming paragraph.", exact=True)).to_be_attached()
    assert transcript.evaluate("node => node.scrollTop") <= 1
    jump.focus()
    jump.press("Enter")
    expect(transcript).to_be_focused()
    expect(page.get_by_text("Final live paragraph.", exact=True)).to_be_visible()
    assert transcript.evaluate("node => node.scrollHeight - node.clientHeight - node.scrollTop") < 8
    expect(jump).to_have_count(0)


def verify_web_fetch(page):
    for restricted in (False,True):
        page.evaluate("location.hash = 'agents?scope=installation'")
        page.get_by_role("button",name="Tools & limits",exact=True).click()
        restriction = page.get_by_role("checkbox",name="Restrict Read approved public webpages")
        if restricted:
            restriction.check()
        expected = "Blocked by installation" if restricted else "Available when tools are enabled"
        expect(restriction.locator("xpath=..")).to_contain_text(expected)
        page.evaluate("location.hash = 'chat'")
        page.get_by_label("Message", exact=True).fill("Read the browser fixture page")
        page.get_by_role("button",name="Send message").click()
        reply = "Webpage access is disabled." if restricted else "The public guide was read."
        expect(page.get_by_text(reply,exact=False).last).to_be_visible()

    # The sweep shares this disposable installation across viewports.
    page.evaluate("location.hash = 'agents?scope=installation'")
    page.get_by_role("button",name="Tools & limits",exact=True).click()
    restriction = page.get_by_role("checkbox",name="Restrict Read approved public webpages")
    restriction.uncheck()
    expect(restriction.locator("xpath=..")).to_contain_text("Available when tools are enabled")

def verify_rail(page, width):
    compact = width <= 1100
    if compact:
        page.get_by_role("button", name="Open navigation").click()
    else:
        page.get_by_role("button", name="Collapse sidebar").click()
    rail = page.locator("#atlas-nav")
    rail.get_by_role("button", name="Administration").click()
    expect(page.get_by_role("link", name="Cognition")).to_have_count(0)
    page.get_by_role("link", name="Team", exact=True).click()
    options = page.get_by_label("Team options")
    options.focus()
    options.press("Enter")
    action = page.get_by_role("button", name="Registration policy")
    expect(action).to_be_visible()
    action.press("Escape")
    expect(action).to_be_hidden()
    expect(options).to_be_focused()
    if compact:
        page.get_by_role("button", name="Open navigation").click()
    if compact:
        rail.get_by_role("button", name="New chat", exact=True).click()
    else:
        rail.get_by_role("link", name="Chat", exact=True).click()
    expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
    expect(page.get_by_role("link", name="Pending actions")).to_be_visible()
    expect(page.get_by_label("Message", exact=True)).to_be_visible()


def exercise(browser, url, token, width):
    page = browser.new_page(viewport={"width":width,"height":850})
    errors = []
    paths = []
    page.on("request", lambda request: paths.append(request.url.removeprefix(url)))
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        sign_in(page,url,token)
        verify_rail(page, width)
        page.evaluate("location.hash = 'integrations'")
        services = page.get_by_role("navigation", name="Workspace services")
        expect(services).to_be_visible()
        assert "/v1/integrations/discord" not in paths and "/v1/admin/account-mail" not in paths
        services.get_by_role("button", name="Email relay").click()
        mail = page.get_by_role("dialog", name="Account email")
        expect(mail).to_be_visible()
        mail.get_by_role("button", name="Close", exact=True).click()
        if width < 768:
            page.get_by_role("button", name="Return to chat").click()
            expect(page.get_by_label("Message", exact=True)).to_be_visible()
        page.keyboard.press("Control+k")
        search = page.get_by_label("Find a page")
        expect(page.get_by_role("option", name="Cognition")).to_have_count(0)
        search.fill("Cognition")
        expect(page.get_by_role("option", name="Cognition")).to_be_visible()
        search.fill("no such destination")
        expect(page.get_by_text("No matching pages.")).to_be_visible()
        search.fill("MCP")
        expect(page.get_by_role("option", name="MCP servers", exact=False)).to_be_visible()
        search.press("Enter")
        expect(page.get_by_role("heading", name="Integrations", exact=True)).to_be_visible()
        navigation = page.get_by_role("navigation", name="Integration sections")
        picker = page.get_by_role("combobox", name="Integration sections")

        def check_section(label, key):
            if width <= 760:
                expect(picker).to_have_value(key)
            else:
                expect(navigation.get_by_role("link", name=label)).to_have_attribute("aria-current","page")

        def switch_section(label):
            if width <= 760:
                picker.select_option(label=label)
            else:
                navigation.get_by_role("link", name=label).click()

        check_section("MCP servers", "mcp")
        expect(page.get_by_role("heading", name="MCP connections")).to_be_visible()
        assert "/v1/integrations/discord" not in paths and "/v1/skills/manage" not in paths
        page.reload()
        check_section("MCP servers", "mcp")
        switch_section("Connections")
        expect(page.get_by_role("heading", name="Discord")).to_be_visible()
        assert "/v1/integrations/discord" in paths
        searxng = page.get_by_role("region", name="SearXNG")
        searxng.get_by_role("button", name="Test SearXNG connection").click()
        expect(searxng.get_by_text("SearXNG fallback succeeded. Primary search: SearXNG rate limit reached.", exact=False)).to_be_visible()
        switch_section("Skills")
        expect(page.get_by_role("heading", name="Assistant skills")).to_be_visible()
        expect(page.get_by_role("button",name="Import skill ZIP")).to_be_visible()
        page.go_back()
        check_section("Connections", "connections")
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
            member_page.keyboard.press("Control+k")
            search = member_page.get_by_label("Find a page")
            search.fill("Discord")
            expect(member_page.get_by_text("No matching pages.")).to_be_visible()
            search.fill("account appearance")
            expect(member_page.get_by_role("option", name="Settings", exact=False)).to_be_visible()
            member_page.keyboard.press("Escape")
            member_page.evaluate("location.hash = 'administration'")
            expect(member_page.get_by_role("heading", name="Page unavailable")).to_be_visible()
            expect(member_page.locator(".controller-summary")).to_have_count(0)
            member_page.evaluate("location.hash = 'chat'")
            expect(member_page.locator('[data-screen="chat"]')).to_be_visible()
            member_page.evaluate("location.hash = 'providers'")
            expect(member_page.get_by_role("heading", name="Page unavailable")).to_be_visible()
        finally:
            member_page.close()
        administrator = page.request.post(url + "/v1/users",headers={"Authorization":"Bearer "+token},
                                           data={"name":f"Workspace admin {width}","role":"admin","confirm":True}).json()
        operator = browser.new_page(viewport={"width":width,"height":850})
        try:
            sign_in(operator,url,administrator["token"])
            operator.evaluate("location.hash = 'administration'")
            expect(operator.locator(".controller-summary")).to_contain_text("Controller online")
            operator.evaluate("location.hash = 'integrations'")
            expect(operator.get_by_role("navigation", name="Workspace services")).to_be_visible()
            expect(operator.get_by_role("button", name="Email relay")).to_have_count(0)
            expect(operator.get_by_role("link", name="Review access")).to_have_count(0)
            operator.evaluate("location.hash = 'integrations?section=skills'")
            expect(operator.get_by_role("heading",name="Discord")).to_be_visible()
            expect(operator.get_by_role("link",name="Skills")).to_have_count(0)
            operator.keyboard.press("Control+k")
            operator.get_by_label("Find a page").fill("MCP")
            expect(operator.get_by_text("No matching pages.")).to_be_visible()
        finally:
            operator.close()
        page.evaluate("location.hash = 'chat'")
        verify_transcript(page)
        verify_web_fetch(page)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors,errors
        print(f"{width}px passed role-aware navigation, search, keyboard selection, integration deep links, scoped loading, transcript following, and webpage policy",flush=True)
    finally:
        page.close()


if __name__ == "__main__":
    os.environ["ATLAS_BROWSER_SEARCH_FALLBACK"] = "1"
    os.environ["ATLAS_BROWSER_WEB_FETCH"] = "1"
    fixture.exercise = exercise
    fixture.browser_check()
