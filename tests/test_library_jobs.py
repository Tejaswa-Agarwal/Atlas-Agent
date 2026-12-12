import sqlite3
import time
from uuid import uuid4


def wait(client, jid):
    for _ in range(100):
        job = client.get("/v1/jobs/"+jid).raise_for_status().json()
        if job["status"] not in ("running", "queued"):
            return job
        time.sleep(.1)
    raise AssertionError(job)


def test_durable_archive_and_copy(team):
    client, path = team
    fid = client.post("/v1/library?name=a.txt", content=b"hello").json()["id"]
    for action in ("zip", "extract", "copy"):
        data = dict(action=action, confirm=True, files=[fid], request_id=uuid4().hex)
        if action == "zip":
            data["name"] = "docs.zip"
        jid = client.post("/v1/library-jobs", json=data).raise_for_status().json()["id"]
        job = wait(client, jid)
        assert job["status"] == "succeeded", job
        assert client.post("/v1/library-jobs", json=data).json()["id"] == jid
        if action == "zip":
            fid = client.get("/v1/library?q=docs.zip").json()[0]["id"]
    files = client.get("/v1/library").json()
    assert sorted(item["name"] for item in files) == ["a.txt", "a.txt", "docs.zip", "docs.zip"]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM library_operations").fetchone() == (3,)


def pause_after_staging(monkeypatch):
    import asyncio
    import threading
    from app.tools import library_zip

    staged = threading.Event()
    release = threading.Event()
    pack = library_zip.pack

    async def blocked(*args, **kwargs):
        await pack(*args, **kwargs)
        staged.set()
        while not release.is_set():
            await asyncio.sleep(.02)

    monkeypatch.setattr(library_zip, "pack", blocked)
    return staged, release


def submit(client, **kwargs):
    fid = client.post("/v1/library", params={"name": "a.txt", **kwargs.get("params", {})},
                      content=b"hello", headers=kwargs.get("headers")).raise_for_status().json()["id"]
    data = dict(action="zip", confirm=True, files=[fid], name="done.zip", request_id=uuid4().hex)
    return client.post("/v1/library-jobs", json=data, **kwargs).raise_for_status().json()["id"]


def test_cancel_after_staging(team, monkeypatch):
    client, _ = team
    staged, release = pause_after_staging(monkeypatch)
    jid = submit(client)
    assert staged.wait(5)
    client.post("/v1/jobs/"+jid+"/cancel").raise_for_status()
    release.set()
    assert wait(client, jid)["status"] == "cancelled"
    assert not client.get("/v1/library?q=done.zip").json()


def test_project_revoke_before_publish(team, monkeypatch):
    client, _ = team
    staged, release = pause_after_staging(monkeypatch)
    member = client.post("/v1/users", json={"name":"Other", "confirm":True}).json()
    project = client.post("/v1/projects", json={"name":"Shared", "confirm":True}).json()["id"]
    path = f"/v1/projects/{project}/members/{member['id']}"
    client.put(path,json={"confirm":True,"enabled":True}).raise_for_status()
    auth = {"Authorization":"Bearer "+member["token"]}
    jid = submit(client, params={"project_id":project}, headers=auth)
    assert staged.wait(5)
    assert client.get("/v1/jobs/"+jid).status_code == 404
    client.put(path,json={"confirm":True,"enabled":False}).raise_for_status()
    release.set()
    assert client.get("/v1/jobs/"+jid,headers=auth).status_code == 404
    for _ in range(40):
        if client.app.state.jobs.task.done():
            break
        time.sleep(.05)
    assert client.app.state.jobs.task.done()
    assert not client.get("/v1/library",params={"project_id":project,"q":"done.zip"}).json()


def test_restart_after_staging(tmp_path, monkeypatch):
    import secrets
    from fastapi.testclient import TestClient
    from pydantic import SecretStr
    from app.config import Settings
    from app.main import create_app

    owner = secrets.token_urlsafe()
    settings = Settings(SecretStr(owner), tmp_path/"files.db", ())
    headers = {"Authorization":"Bearer "+owner}
    with monkeypatch.context() as patch:
        staged, _ = pause_after_staging(patch)
        with TestClient(create_app(settings), headers=headers) as client:
            jid = submit(client)
            assert staged.wait(5)
            assert not client.get("/v1/library?q=done.zip").json()
    with TestClient(create_app(settings), headers=headers) as client:
        job = wait(client, jid)
        assert job["status"] == "succeeded" and job["attempts"] == 2
        assert len(client.get("/v1/library?q=done.zip").json()) == 1
