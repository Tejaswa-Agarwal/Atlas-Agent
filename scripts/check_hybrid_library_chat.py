"""Exercise scoped attachment selection and permission loss between listing and download."""
from playwright.sync_api import expect

import check_chat_browser as fixture
from check_workspace_browser import sign_in


def exercise(browser, url, token, width):
    owner = browser.new_page()
    headers = {"Authorization": "Bearer " + token}

    def create(path, data):
        response = owner.request.post(url + "/v1/" + path, headers=headers, data=data)
        assert response.ok, response.status
        return response.json()

    member = create("users", {"name": f"Editor {width}", "role": "member", "confirm": True})
    project = create("projects", {"name": f"Research {width}", "confirm": True})["id"]
    membership = url + "/v1/projects/" + project + "/members/" + member["id"]
    resource = create("library?name=survey.csv&project_id=" + project, b"response,count\nyes,20")
    download = url + "/v1/library/" + resource["id"]
    page = browser.new_page(viewport={"width": width, "height": 844})
    try:
        assert owner.request.put(membership, headers=headers, data={"enabled": True, "confirm": True}).ok
        sign_in(page, url, member["token"])
        assert page.request.post(url + "/v1/library?name=personal.txt", headers={"Authorization": "Bearer " + member["token"]}, data=b"Private").ok
        page.goto(url + "/dashboard/#chat?project=" + project)
        page.get_by_role("button", name="Attachments", exact=True).click()
        page.get_by_role("button", name="Browse project files").click()
        entry = page.get_by_role("button", name="survey.csv")
        expect(entry).to_be_visible()
        expect(page.get_by_role("button", name="personal.txt")).to_have_count(0)
        assert owner.request.put(membership, headers=headers, data={"enabled": False, "confirm": True}).ok
        with page.expect_response(download) as denied:
            entry.click()
        assert denied.value.status == 404
        expect(page.get_by_text("File unavailable or incomplete.", exact=False)).to_be_visible()
        expect(page.get_by_role("button", name="Save to chat")).to_have_count(0)
        page.reload()
        expect(entry).to_have_count(0)
        assert page.request.get(download).status == 404
        print(width, "project listing and revoked attachment passed", flush=True)
    finally:
        page.close()
        owner.close()


if __name__ == "__main__":
    fixture.exercise = exercise
    fixture.browser_check((390, 1440))
