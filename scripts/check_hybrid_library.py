"""Exercise populated project libraries on the disposable browser fixture."""
import argparse
from pathlib import Path

from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    page = browser.new_page()
    headers = {"Authorization": "Bearer " + token}

    def post(path, **kwargs):
        response = page.request.post(url + "/v1/" + path, headers=headers, **kwargs)
        assert response.ok, (path, response.status)
        return response.json()

    pid = post("projects", data={"name": "Readly", "confirm": True})["id"]
    post("projects", data={"name": "Coursework", "confirm": True})
    post("conversations", data={"name": "Launch planning", "project_id": pid})
    for name in ["Research", "Deliverables", "Screenshots", "Long folder " + "x"*55]:
        post("library-folders", params={"project_id": pid}, data={"name": name, "confirm": True})
    for name in ["Reader survey.csv", "Launch notes.md", "Long filename " + "x"*72 + ".txt"]:
        post("library", params={"name": name, "project_id": pid}, data=b"Sample text")
    # Use a separate cookie jar so no owner login can satisfy viewer requests.
    viewer = post("users", data={"name": "Library viewer", "role": "viewer", "confirm": True})
    membership = url + "/v1/projects/" + pid + "/members/" + viewer["id"]
    guest = browser.new_page(viewport={"width": 390, "height": 844})
    sign_in(guest, url, viewer["token"], viewer=True)
    listing = url + "/v1/library?project_id=" + pid
    assert guest.request.get(listing).status == 404
    assert page.request.put(membership, headers=headers, data={"enabled": True, "confirm": True}).ok
    guest.goto(url + "/dashboard/#files?project=" + pid)
    link = guest.get_by_role("link", name="Download Reader survey.csv")
    expect(link).to_be_visible()
    download = url + link.get_attribute("href")
    assert guest.request.get(download).body() == b"Sample text"
    for name in ["New folder", "Select files", "Upload to library", "New file"]:
        expect(guest.get_by_role("button", name=name, exact=True)).to_have_count(0)
    assert page.request.put(membership, headers=headers, data={"enabled": False, "confirm": True}).ok
    assert guest.request.get(download).status == 404
    assert guest.request.get(listing).status == 404
    guest.reload()
    expect(guest.get_by_label("Workspace scope")).to_be_visible()
    expect(link).to_have_count(0)
    guest.close()
    # Publish a file at the queue lookup boundary. The first listing must include it
    # even when the worker has already left the active queue by the time we look.
    sign_in(page, url, token)
    events = []

    def lookup(route):
        post("library", params={"name": "Recovered.txt"}, data=b"Published")
        events.append("published")
        route.continue_()

    page.on("request", lambda request: events.append("list") if "/v1/library?" in request.url else None)
    page.route("**/v1/library-jobs*", lookup, times=1)
    page.goto(url + "/dashboard/#files")
    recovered = page.get_by_role("link", name="Download Recovered.txt")
    expect(recovered).to_be_visible()
    assert events[:2] == ["published", "list"], events
    page.route("**/v1/library-jobs*", lambda route: route.fulfill(
        status=503, json={"detail": "Queue unavailable"}), times=1)
    page.reload()
    expect(recovered).to_be_visible()
    retry = page.get_by_role("button", name="Retry task lookup")
    retry.click()
    expect(retry).to_have_count(0)
    expect(recovered).to_be_visible()
    page.close()
    print("Library recovery ordering and lookup retry passed", flush=True)
    print("Viewer membership and revocation passed", flush=True)
    for width, height in [(1440, 920), (390, 844), (320, 640), (768, 1024)]:
        for theme in ("light", "dark"):
            page = browser.new_page(viewport={"width": width, "height": height},
                                    color_scheme=theme, reduced_motion="reduce")
            page.set_default_timeout(6000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def capture(name):
                page.evaluate("document.fonts.ready")
                page.wait_for_timeout(300)
                if destination:
                    folder = destination / theme
                    folder.mkdir(exist_ok=True, parents=True)
                    page.screenshot(path=folder / f"{name}-{width}.png")
                assert not errors, errors
                overflow = page.evaluate("""() => [...document.querySelectorAll(
                    'html,.management,.project-workspace,.library-toolbar,.library-location,.library-item'
                )].filter(n=>n.scrollWidth>n.clientWidth+1).map(n=>n.className)""")
                assert not overflow, (name, width, overflow)

            sign_in(page, url, token)
            page.evaluate("location.hash='projects'")
            page.locator(".project-workspace").get_by_role("button", name="Readly", exact=True).click()
            expect(page.get_by_text("Launch planning", exact=True)).to_be_visible()
            capture("projects")
            if width < 768:
                page.get_by_role("button", name="Search projects").click()
            page.get_by_label("Filter projects").fill("unmatched")
            expect(page.get_by_text("No matching projects.")).to_be_visible()
            page.get_by_label("Filter projects").fill("")
            page.get_by_role("link", name="Project files").click()
            expect(page.get_by_label("Workspace scope")).to_have_value(pid)
            file = page.get_by_role("link", name="Download Reader survey.csv")
            expect(file).to_be_visible()
            capture("files")
            if width < 768:
                controls = [page.get_by_label("Folder", exact=True), page.get_by_label("File library"),
                            page.get_by_role("button", name="Select files", exact=True)]
                boxes = [control.bounding_box() for control in controls]
                assert max(b["y"] for b in boxes) - min(b["y"] for b in boxes) < 5, boxes
                assert all(a["x"]+a["width"] <= b["x"] for a,b in zip(boxes, boxes[1:])), boxes
                page.get_by_role("button", name="Search files").click()
            page.get_by_label("Filter files").fill("Launch")
            expect(file).to_have_count(0)
            page.get_by_label("Filter files").fill("")
            expect(file).to_be_visible()
            page.get_by_role("button", name="Select files", exact=True).click()
            page.get_by_label("Select Reader survey.csv").check()
            expect(page.get_by_text("1 selected", exact=True)).to_be_visible()
            page.get_by_role("button", name="Done", exact=True).click()
            expect(page.get_by_text("1 selected", exact=True)).to_have_count(0)
            page.get_by_label("Workspace scope").select_option("")
            expect(file).to_have_count(0)
            expect(page.locator(".folder-strip")).to_have_count(0)
            page.close()
            print(width, theme, "passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    destination = parser.parse_args().screenshots
    fixture.exercise = exercise
    fixture.browser_check((1440,))
