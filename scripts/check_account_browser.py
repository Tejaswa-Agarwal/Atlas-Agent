"""Exercise account settings on desktop and mobile with disposable credentials."""
from playwright.sync_api import expect

import check_chat_browser as fixture

PASSWORD = "disposable browser password"
CHANGED = "changed disposable browser password"


def sign_in(page,url,username,password,*,remember=False):
    page.goto(url+"/dashboard/")
    expect(page.get_by_role("heading",name="Sign in to Atlas")).to_be_visible()
    page.get_by_label("Operator login").fill(username)
    page.get_by_label("Passphrase").fill(password)
    if remember:
        page.get_by_label("Remember me on this device").check()
    page.get_by_role("button",name="Continue").click()
    expect(page.get_by_role("heading",name="Start a conversation")).to_be_visible()


def exercise(browser,url,token,width):
    page=browser.new_page(viewport={"width":width,"height":850})
    second=browser.new_page(viewport={"width":width,"height":850})
    try:
        invite=page.request.post(url+"/v1/browser/invitations",headers={"Authorization":"Bearer "+token},
                                 data={"name":"Fixture","confirm":True}).json()
        username=f"account-fixture-{width}"
        page.goto(url+"/dashboard/#invite="+invite["code"])
        expect(page.get_by_role("heading",name="Accept invitation")).to_be_visible()
        page.get_by_label("Operator login").fill(username)
        page.get_by_label("Passphrase").fill(PASSWORD)
        page.get_by_role("button",name="Continue").click()
        expect(page.get_by_role("heading",name="Start a conversation")).to_be_visible()
        sign_in(second,url,username,PASSWORD,remember=True)

        page.get_by_role("button",name="Account settings").click()
        page.get_by_label("Display name").fill("Updated fixture profile")
        page.get_by_label("Username").fill(username+"-new")
        page.get_by_label("Current password").fill(PASSWORD)
        page.get_by_role("button",name="Save profile").click()
        expect(page.get_by_label("Display name")).to_have_value("Updated fixture profile")
        page.get_by_role("link",name="Sessions and devices").click()
        expect(page.locator(".device-list li")).to_have_count(2)
        page.get_by_role("button",name="Sign out Chrome on Linux").click()
        page.get_by_role("button",name="Confirm sign out").click()
        expect(page.locator(".device-list li")).to_have_count(1)
        second.reload()
        expect(second.get_by_role("heading",name="Sign in to Atlas")).to_be_visible()

        page.get_by_role("link",name="Security").click()
        page.get_by_label("Current password").fill(PASSWORD)
        page.get_by_label("New password",exact=True).fill(CHANGED)
        page.get_by_label("Confirm new password").fill(CHANGED)
        page.get_by_role("button",name="Change password").click()
        expect(page.get_by_role("heading",name="Sign in to Atlas")).to_be_visible()
        sign_in(second,url,username+"-new",CHANGED)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        print(f"{width}px passed profile, remembered session, device revocation and password rotation",flush=True)
    finally:
        second.close()
        page.close()


if __name__=="__main__":
    fixture.exercise=exercise
    fixture.browser_check()
