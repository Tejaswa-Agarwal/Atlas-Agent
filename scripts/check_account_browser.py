"""Exercise account settings on desktop and mobile with disposable credentials."""
from base64 import b32decode
import json
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from zipfile import ZipFile
import sys

from PIL import Image
from playwright.sync_api import expect

import check_chat_browser as fixture

sys.path.insert(0,str(fixture.ROOT))
from app.core.account_factor import code

PASSWORD = "disposable browser password"
CHANGED = "changed disposable browser password"


def sign_in(page,url,username,password,*,remember=False):
    page.goto(url+"/dashboard/")
    expect(page.get_by_role("heading",name="Sign in")).to_be_visible()
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password", exact=True).fill(password)
    if remember:
        page.get_by_label("Remember me").check()
    page.get_by_role("button",name="Sign in").click()
    expect(page.get_by_role("heading",name="What can I help with?")).to_be_visible()


def exercise(browser,url,token,width):
    page=browser.new_page(viewport={"width":width,"height":850})
    second=browser.new_page(viewport={"width":width,"height":850})
    operator=browser.new_page(viewport={"width":width,"height":850})
    try:
        invite=page.request.post(url+"/v1/browser/invitations",headers={"Authorization":"Bearer "+token},
                                 data={"name":"Fixture","confirm":True}).json()
        username=f"account-fixture-{width}"
        if width < 1200:
            page.goto(url+"/dashboard/")
            page.get_by_role("button", name="Other sign-in options").click()
            page.get_by_role("button", name="Enter invitation code").click()
            page.get_by_label("Invitation code").fill(invite["code"])
            page.get_by_role("button",name="Continue").click()
            assert invite["code"] not in page.url
        else:
            page.goto(url+"/dashboard/#invite="+invite["code"])
        expect(page.get_by_role("heading",name="Accept invitation")).to_be_visible()
        page.get_by_label("Username").fill(username)
        page.get_by_label("Password", exact=True).fill(PASSWORD)
        page.get_by_role("button",name="Continue").click()
        expect(page.get_by_role("heading",name="What can I help with?")).to_be_visible()
        sign_in(second,url,username,PASSWORD,remember=True)

        if width < 1200:
            page.get_by_role("button",name="Open navigation").click()
        page.get_by_role("button",name="Account settings").click()
        page.get_by_label("Display name").fill("Updated fixture profile")
        page.get_by_label("Username").fill(username+"-new")
        page.get_by_label("Current password").fill(PASSWORD)
        page.get_by_role("button",name="Save profile").click()
        expect(page.get_by_label("Display name")).to_have_value("Updated fixture profile")
        photo=BytesIO()
        Image.new("RGB",(2,2),"green").save(photo,format="PNG")
        page.get_by_label("Upload profile picture").set_input_files({"name":"avatar.png","mimeType":"image/png","buffer":photo.getvalue()})
        expect(page.get_by_role("img",name="Your profile picture")).to_be_visible()
        fixture.personal_section(page, "Privacy and data")
        with page.expect_download() as download:
            page.get_by_role("link",name="Download personal archive").click()
        with ZipFile(download.value.path()) as archive:
            assert b"Updated fixture profile" in archive.read("profile.jsonl")
            assert archive.read("avatar.png").startswith(b"\x89PNG")
        fixture.personal_section(page, "Profile")
        page.get_by_role("button",name="Remove profile picture").click()
        expect(page.get_by_role("img",name="Your profile picture")).to_have_count(0)

        fixture.personal_section(page, "Sessions and devices")
        expect(page.locator(".device-list li")).to_have_count(2)
        page.get_by_role("button",name="Sign out Chrome on Linux").click()
        page.get_by_role("button",name="Confirm sign out").click()
        expect(page.locator(".device-list li")).to_have_count(1)
        second.reload()
        expect(second.get_by_role("heading",name="Sign in")).to_be_visible()

        fixture.personal_section(page, "Security")
        page.get_by_label("Current password").fill(PASSWORD)
        page.get_by_label("New password",exact=True).fill(CHANGED)
        page.get_by_label("Confirm new password").fill(CHANGED)
        page.get_by_role("button",name="Change password").click()
        expect(page.get_by_role("heading",name="Sign in")).to_be_visible()
        sign_in(second,url,username+"-new",CHANGED)
        operator.goto(url+"/dashboard/")
        operator.get_by_role("button", name="Other sign-in options").click()
        operator.get_by_role("button", name="Use a bearer token").click()
        operator.get_by_label("Bearer token",exact=True).fill(token)
        operator.get_by_role("button",name="Sign in", exact=True).click()
        expect(operator.get_by_role("heading",name="What can I help with?")).to_be_visible()
        operator.evaluate("location.hash='team'")
        operator.get_by_label("Team options").click()
        operator.get_by_role("button",name="Account email",exact=True).click()
        relay=operator.get_by_role("dialog",name="Account email")
        relay.get_by_label("Sender address").fill("atlas@example.test")
        relay.get_by_label("Relay username").fill("atlas@example.test")
        relay.get_by_label("App password").fill("disposable email relay password")
        relay.get_by_role("button",name="Save email relay").click()
        relay.get_by_label("Test recipient").fill("tester@example.test")
        relay.get_by_role("button",name="Send test email").click()
        expect(relay.get_by_text("The relay accepted the test message.")).to_be_visible()
        relay.get_by_role("button",name="Close",exact=True).click()
        visitor=browser.new_page(viewport={"width":width,"height":850})
        try:
            visitor.goto(url+"/dashboard/")
            expect(visitor.get_by_role("button",name="Create account")).to_have_count(0)
            operator.get_by_label("Team options").click()
            operator.get_by_role("button",name="Registration policy").click()
            policy=operator.get_by_role("dialog",name="Registration policy")
            policy.get_by_label("Allow verified public registration").check()
            policy.get_by_role("button",name="Save registration policy").click()
            visitor.reload()
            visitor.get_by_role("button",name="Create account").click()
            visitor.get_by_label("Email address",exact=True).fill(f"open-{width}@example.test")
            visitor.get_by_role("button",name="Send registration link").click()
            expect(visitor.get_by_text("If registration is available",exact=False)).to_be_visible()
            link=None
            for _ in range(50):
                record=json.loads(Path(os.environ["ATLAS_BROWSER_MAIL_FIXTURE"]).read_text().splitlines()[-1])
                if record[0]==f"open-{width}@example.test" and record[1]=="Join your Atlas workspace":
                    link=record[2].splitlines()[-1]
                    break
                visitor.wait_for_timeout(20)
            assert link
            visitor.goto(link)
            visitor.get_by_label("Display name").fill(f"Open member {width}")
            visitor.get_by_label("Username").fill(f"open-member-{width}")
            visitor.get_by_label("Password", exact=True).fill(PASSWORD)
            visitor.get_by_role("button",name="Create account",exact=True).click()
            expect(visitor.get_by_role("heading",name="What can I help with?")).to_be_visible()
            operator.get_by_label("Team options").click()
            operator.get_by_role("button",name="Registration policy").click()
            policy.get_by_label("Allow verified public registration").uncheck()
            policy.get_by_role("button",name="Save registration policy").click()
        finally:
            visitor.close()


        if width < 1200:
            second.get_by_role("button",name="Open navigation").click()
        second.get_by_role("button",name="Account settings").click()
        fixture.personal_section(second, "Account")
        email=f"fixture-{width}@example.test"
        second.get_by_label("New email address").fill(email)
        second.get_by_label("Current password").fill(CHANGED)
        second.get_by_role("button",name="Send verification link").click()
        expect(second.get_by_text(f"Check {email} for a verification link.")).to_be_visible()
        address,title,content=json.loads(Path(os.environ["ATLAS_BROWSER_MAIL_FIXTURE"]).read_text().splitlines()[-1])
        assert address==email and title=="Verify your Atlas email address"
        page.goto(content.splitlines()[-1])
        page.get_by_role("button",name="Verify email",exact=True).click()
        expect(page.get_by_text("Email address verified.")).to_be_visible()
        second.reload()
        expect(second.get_by_text("Verified address · "+email)).to_be_visible()

        operator.get_by_label("Search members").fill(username+"-new")
        operator.get_by_role("button",name="Manage Updated fixture profile").click()
        operator.get_by_label("Action").select_option("recover")
        operator.get_by_role("button",name="Apply account action").click()
        link=operator.get_by_label("Recovery link",exact=True).input_value()
        page.goto(link)
        expect(page.get_by_role("heading",name="Reset password")).to_be_visible()
        page.get_by_label("New password",exact=True).fill(PASSWORD)
        page.get_by_label("Confirm new password").fill(PASSWORD)
        page.get_by_role("button",name="Reset password").click()
        expect(page.get_by_text("Password reset. Sign in with your new password.")).to_be_visible()
        sign_in(page,url,username+"-new",PASSWORD)
        if width < 1200:
            page.get_by_role("button",name="Open navigation").click()
        page.get_by_role("button",name="Account settings").click()
        fixture.personal_section(page, "Security")
        page.get_by_label("Password for two-factor setup").fill(PASSWORD)
        page.get_by_role("button",name="Set up two-factor authentication").click()
        key=page.get_by_label("Setup key").input_value()
        setup=page.get_by_role("heading",name="Two-factor authentication").locator("..")
        setup.get_by_label("Current password").fill(PASSWORD)
        setup.get_by_label("Authenticator code").fill(code(b32decode(key),int(time())//30))
        setup.get_by_role("button",name="Enable two-factor authentication").click()
        recovery_codes=page.get_by_label("Recovery codes").inner_text().splitlines()
        assert len(recovery_codes)==8
        page.get_by_role("button",name="Sign out",exact=True).click()
        expect(page.get_by_role("heading",name="Sign in")).to_be_visible()
        page.get_by_label("Username").fill(username+"-new")
        page.get_by_label("Password", exact=True).fill(PASSWORD)
        page.get_by_role("button",name="Sign in").click()
        page.get_by_label("Authenticator or recovery code").fill(recovery_codes[0])
        page.get_by_role("button",name="Sign in").click()
        expect(page.get_by_role("heading",name="Account Settings")).to_be_visible()

        operator.get_by_role("button",name="Close",exact=True).click()
        operator.get_by_role("button",name="Manage Updated fixture profile").click()
        operator.get_by_label("Action").select_option("suspend")
        operator.get_by_role("button",name="Apply account action").click()
        expect(operator.get_by_text("member · Suspended",exact=True)).to_be_visible()
        page.reload()
        expect(page.get_by_role("heading",name="Sign in")).to_be_visible()
        operator.get_by_role("button",name="Manage Updated fixture profile").click()
        operator.get_by_label("Action").select_option("reactivate")
        operator.get_by_role("button",name="Apply account action").click()
        expect(operator.get_by_text("member · Suspended",exact=True)).to_have_count(0)
        page.get_by_label("Username").fill(username+"-new")
        page.get_by_label("Password", exact=True).fill(PASSWORD)
        page.get_by_role("button",name="Sign in").click()
        page.get_by_label("Authenticator or recovery code").fill(recovery_codes[1])
        page.get_by_role("button",name="Sign in").click()
        if width < 1200:
            page.get_by_role("button",name="Open navigation").click()
        page.get_by_role("button",name="Account settings").click()
        fixture.personal_section(page, "Privacy and data")
        page.get_by_role("button",name="Delete account",exact=True).click()
        dialog=page.get_by_role("dialog",name="Delete your account")
        dialog.get_by_label("Current password").fill(PASSWORD)
        dialog.get_by_label("Authenticator or recovery code").fill(recovery_codes[2])
        dialog.get_by_role("button",name="Delete account permanently").click()
        expect(page.get_by_role("heading",name="Sign in")).to_be_visible()
        operator.get_by_label("Search members").fill("")
        operator.get_by_label("Account status",exact=True).select_option("deleted")
        expect(operator.get_by_text("Deleted account",exact=True)).to_be_visible()


        operator.goto(url+"/dashboard/#account?section=security")
        operator.get_by_text("Transfer ownership",exact=True).click()
        operator.get_by_label("Recipient username").fill(f"open-member-{width}")
        operator.get_by_label("Deployment token",exact=True).fill(token)
        operator.get_by_label("I understand the access changes").check()
        operator.get_by_role("button",name="Offer ownership").click()
        expect(operator.get_by_role("button",name="Cancel transfer")).to_be_visible()
        sign_in(page,url,f"open-member-{width}",PASSWORD)
        if width < 1200:
            page.get_by_role("button",name="Open navigation").click()
        page.get_by_role("button",name="Account settings").click()
        fixture.personal_section(page, "Security")
        page.get_by_label("Confirm account password").fill(PASSWORD)
        page.get_by_label("I understand the access changes").check()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button",name="Accept ownership").click()
        expect(page.get_by_role("heading",name="Sign in")).to_be_visible()
        operator.reload()
        expect(operator.get_by_role("heading",name="Sign in")).to_be_visible()
        assert operator.request.get(url+"/v1/me",headers={"Authorization":"Bearer "+token}).status==401
        assert page.request.post(url+"/v1/browser/login",headers={"origin":url},
            data={"login":f"open-member-{width}","password":PASSWORD}).json()["role"]=="owner"
        print(f"{width}px passed ownership transfer, profile, avatar, private export, remembered session, device revocation, email verification, registration, password rotation, two-factor sign-in, recovery, suspension and deletion",flush=True)
    finally:
        operator.close()
        second.close()
        page.close()


if __name__=="__main__":
    fixture.exercise=exercise
    with TemporaryDirectory() as directory:
        os.environ["ATLAS_BROWSER_MAIL_FIXTURE"]=str(Path(directory)/"fixture-mail.jsonl")
        for width in (1280,390):
            fixture.browser_check((width,))
