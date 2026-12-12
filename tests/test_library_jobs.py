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
