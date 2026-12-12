import subprocess

import pytest

from app.tools import git_skills
from test_durable_chat_tasks import controller, frame

ENDPOINT = "/v1/skills/import-git"


@pytest.fixture
def skill_mirror(tmp_path):
    if not git_skills.GIT.is_file():
        pytest.skip("system Git unavailable")
    work = tmp_path/"work"
    mirror = tmp_path/"mirror.git"
    work.mkdir()

    def git(*args):
        result = subprocess.run([str(git_skills.GIT),"-C",str(work),*args],capture_output=True,check=True,text=True)
        return result.stdout.strip()

    git("init","-q")
    git("config","user.name","Atlas fixture")
    git("config","user.email","fixture@example.invalid")
    directory = work/"guides"/"tidy"
    directory.mkdir(parents=True)

    def record(message):
        git("add",".")
        git("commit","-qm",message)
        return git("rev-parse","HEAD")

    header = "---\nname: tidy\ndescription: Organize a notebook.\n---\n"
    (directory/"SKILL.md").write_text(header+"Original pinned instructions.")
    (directory/"reference.md").write_text("Reference text")
    original = record("original")
    (directory/"SKILL.md").write_text(header+"Updated instructions.")
    update = record("update")
    (directory/"link.md").symlink_to("reference.md")
    unsafe = record("unsafe link")
    (directory/"link.md").unlink()
    git("add",".")
    git("update-index","--add","--cacheinfo","160000",original,"guides/tidy/submodule")
    git("commit","-qm","unsafe submodule")
    submodule = git("rev-parse","HEAD")
    git("update-index","--force-remove","guides/tidy/submodule")
    asset = directory/"assets"/"icon.png"
    asset.parent.mkdir()
    from base64 import b64decode
    asset.write_bytes(b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR4nGNgAAIAAAUAAXpeqz8AAAAASUVORK5CYII="))
    with_asset = record("bounded asset")
    git("clone","-q","--bare",str(work),str(mirror))

    def spec(commit,path="guides/tidy"):
        return {"mirror":str(mirror),"commit":commit,"path":path}

    return {"asset":spec(with_asset),"original":spec(original),"update":spec(update),"unsafe":spec(unsafe),
            "submodule":spec(submodule),"bad-path":spec(original,"../tidy"),
            "branch":spec("HEAD"),"missing":spec("f"*40)}


def test_import_pin_provenance_and_update_reset(controller, skill_mirror):
    _,start = controller
    with start(lambda _:frame("Ready"),git_skill_sources=skill_mirror) as client:
        member = client.post("/v1/users",json={"name":"Fixture","confirm":True}).raise_for_status().json()
        auth = {"Authorization":"Bearer "+member["token"]}
        assert client.post(ENDPOINT,headers=auth,json={"source":"original","confirm":True}).status_code == 403
        assert client.get("/v1/skills/git-sources",headers=auth).status_code == 403
        assert "mirror.git" not in client.get("/v1/skills/git-sources").text
        assert client.post(ENDPOINT,json={"source":"original","confirm":True}).raise_for_status().json() == {"id":"tidy","enabled":False}
        path = "/v1/skills/manage/tidy"
        details = client.get(path).raise_for_status().json()
        assert details["instructions"] == "Original pinned instructions."
        assert details["source"] == {"id":"original","commit":skill_mirror["original"]["commit"],"directory":"guides/tidy"}
        assert details["references"] == ["reference.md"]
        assert client.get(path+"/reference",params={"path":"reference.md"}).json() == {"text":"Reference text"}
        assert client.get(path+"/reference",params={"path":"reference.md"},headers=auth).status_code == 403
        client.put(path,json={"confirm":True,"enabled":True}).raise_for_status()
        client.put(path+"/grants",json={"confirm":True,"enabled":True,"scope":"personal","subject":member["id"]}).raise_for_status()
        assert "tidy" in {item["id"] for item in client.get("/v1/skills",headers=auth).json()}
        assert client.post(ENDPOINT,json={"source":"update","confirm":True}).status_code == 409
        client.post(ENDPOINT,json={"source":"update","confirm":True,"replace":True}).raise_for_status()
        updated = client.get(path).json()
        assert updated["instructions"] == "Updated instructions." and not updated["enabled"] and not updated["grants"]


def test_import_rejects_unapproved_and_unsafe_sources(controller, skill_mirror):
    _,start = controller
    with start(lambda _:frame("Ready"),git_skill_sources=skill_mirror) as client:
        assert client.post(ENDPOINT,json={"source":"unknown","confirm":True}).status_code == 404
        for source in ("unsafe","submodule","bad-path","branch","missing"):
            assert client.post(ENDPOINT,json={"source":source,"confirm":True}).status_code == 422
        assert client.get("/v1/skills/manage/tidy").status_code == 404


def test_skill_versions_can_be_restored_disabled(controller,skill_mirror):
    _,start = controller
    with start(lambda _:frame("Ready"),git_skill_sources=skill_mirror) as client:
        path = "/v1/skills/manage/tidy"
        client.post(ENDPOINT,json={"source":"original","confirm":True}).raise_for_status()
        client.post(ENDPOINT,json={"source":"update","confirm":True,"replace":True}).raise_for_status()
        saved, = client.get(path+"/versions").raise_for_status().json()
        assert saved["commit"] == skill_mirror["original"]["commit"]
        archive = path+f"/versions/{saved['id']}"
        assert client.get(archive).raise_for_status().json()["instructions"] == "Original pinned instructions."
        client.put(path,json={"enabled":True,"confirm":True}).raise_for_status()
        client.put(path+"/grants",json={"enabled":True,"confirm":True,"scope":"personal","subject":"owner"}).raise_for_status()
        member = client.post("/v1/users",json={"name":"Reader","confirm":True}).raise_for_status().json()
        auth = {"Authorization":"Bearer "+member["token"]}
        assert client.get(archive,headers=auth).status_code == 403
        assert client.post(archive+"/restore",headers=auth,json={"confirm":True}).status_code == 403
        client.post(archive+"/restore",json={"confirm":True}).raise_for_status()
        restored = client.get(path).raise_for_status().json()
        assert not restored["enabled"] and not restored["grants"]
        assert restored["instructions"] == "Original pinned instructions."
        for _ in range(5):
            client.post(ENDPOINT,json={"source":"update","confirm":True,"replace":True}).raise_for_status()
        assert len(client.get(path+"/versions").raise_for_status().json()) == 4
        client.request("DELETE",path,json={"confirm":True}).raise_for_status()
        assert client.get(path+"/versions").raise_for_status().json() == []


def test_pinned_git_skill_import_retains_inert_asset(controller,skill_mirror):
    pytest.importorskip("PIL.Image")
    _,start = controller
    with start(lambda _:frame("Ready"),git_skill_sources=skill_mirror) as client:
        client.post(ENDPOINT,json={"source":"asset","confirm":True}).raise_for_status()
        path = "/v1/skills/manage/tidy"
        installed = client.get(path).raise_for_status().json()
        assert installed["assets"] == ["assets/icon.png"] and not installed["enabled"]
        download = client.get(path+"/asset",params={"path":"assets/icon.png"}).raise_for_status()
        assert download.content.startswith(b"\x89PNG")
