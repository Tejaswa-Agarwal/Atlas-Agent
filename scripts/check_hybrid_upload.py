"""Interrupt multi-file uploads against the disposable controller, including a lost success response."""
import argparse
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    for theme in ("light", "dark"):
        page = browser.new_page(viewport={"width": width, "height": 920 if width==1440 else 844},
                                color_scheme=theme, reduced_motion="reduce")
        page.set_default_timeout(8000)
        attempts = []
        held = []
        listings = []

        def capture(name):
            if destination:
                folder = destination / theme
                folder.mkdir(exist_ok=True, parents=True)
                page.screenshot(path=folder / f"{name}-{width}.png")

        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def intercept(route):
            if route.request.method != "POST":
                listings.append(route)
                if len(listings)>1:
                    route.continue_()
                return
            name = parse_qs(urlsplit(route.request.url).query)["name"][0]
            attempts.append(name)
            if len(attempts)==2:
                held.append(route)
            elif name=="Uncertain.txt":
                assert route.fetch().status==201
                route.abort("failed")
            else:
                route.continue_()

        def select(names):
            page.get_by_role("button",name="Upload to library").click()
            form = page.get_by_role("dialog",name="Upload to library")
            form.get_by_label("Choose files").set_input_files([
                {"name":name,"mimeType":"text/plain","buffer":b"Survey data"} for name in names])
            if len(names)>1:
                form.get_by_label("Choose files").set_input_files({
                    "name":"Remove.txt","mimeType":"text/plain","buffer":b"Do not send"})
                form.get_by_role("button",name="Remove Remove.txt").click()
                expect(form.get_by_role("listitem")).to_have_count(len(names))
                expect(form.get_by_text("Personal / Unfiled")).to_be_visible()
                capture("upload-files")
            form.get_by_role("button",name="Upload",exact=True).click()

        try:
            user=page.request.post(url+"/v1/users", headers={"Authorization":"Bearer "+token},
                                   data={"name":f"Reader {width} {theme}", "role":"member","confirm":True})
            assert user.ok
            sign_in(page,url,user.json()["token"])
            page.route("**/v1/library?*",intercept)
            page.evaluate("location.hash='files'")
            expect(page.get_by_role("progressbar", name="Loading files")).to_be_visible()
            page.wait_for_timeout(300)
            capture("loading-files")
            assert listings
            listings[0].fulfill(status=503,json={"detail":"Temporary listing failure"})
            page.get_by_role("button",name="Retry listing").click()
            expect(page.get_by_role("heading",name="Empty files")).to_be_visible()
            capture("empty-files")
            names = ["Accepted.txt","Reader survey.csv","Notes.md"]
            select(names)
            progress = page.get_by_role("dialog",name="Upload progress")
            expect(progress.get_by_role("status")).to_contain_text("Reader survey.csv")
            expect(progress.get_by_role("progressbar")).to_be_visible()
            expect(progress.get_by_role("button", name="Cancel upload")).to_be_visible()
            capture("upload-progress")
            assert held
            held.pop().fulfill(status=429, json={"detail":"Please wait before retrying."})
            failure = page.get_by_role("dialog",name="Upload failed")
            expect(failure.get_by_role("listitem")).to_have_count(2)
            expect(failure.get_by_text(names[0])).to_have_count(0)
            expect(failure.get_by_role("alert")).to_have_text("Please wait before retrying.")
            capture("upload-failed")
            retry = failure.get_by_role("button",name="Retry upload")
            retry.click()
            expect(page.get_by_role("link",name="Download Notes.md").first).to_be_visible()
            expect(page.get_by_role("dialog")).to_have_count(0)
            assert attempts==names[:2]+names[1:], attempts
            select(["Uncertain.txt"])
            expect(failure.get_by_role("checkbox")).not_to_be_checked()
            retry.click()
            expect(failure).to_be_visible()
            failure.get_by_role("button",name="Cancel").click()
            expect(page.get_by_role("link",name="Download Uncertain.txt").first).to_be_visible()
            assert attempts.count("Uncertain.txt")==1
            assert not errors,errors
            print(width,theme,"partial retry and lost response passed",flush=True)
        finally:
            page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots",type=Path)
    destination = parser.parse_args().screenshots
    fixture.exercise = exercise
    fixture.browser_check((390,1440))
