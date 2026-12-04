import json
import sqlite3
import time

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.memory.conversation_summary import BATCH


def seed(path, cid, rows, *, project=None):
    with sqlite3.connect(path) as db:
        return [db.execute("""INSERT INTO session_turns(author,project_id,conversation_id,prompt,reply)
                             VALUES('owner',?,?,?,?)""", (project, cid, prompt, reply)).lastrowid
                for prompt, reply in rows]


def filler(count):
    return [(f"Chat {idx}", "Noted.") for idx in range(count)]


def wait_run(client, rid, status="completed"):
    for _ in range(150):
        run = client.get(f"/v1/runs/{rid}").raise_for_status().json()
        if run["status"] == status:
            return
        time.sleep(.02)
    raise AssertionError(run)


def summary(path, cid):
    with sqlite3.connect(path) as db:
        return db.execute("SELECT through_turn,entries FROM conversation_summaries WHERE conversation_id=?",
                          (cid,)).fetchone()


def excerpts(messages):
    return "\n".join(message["content"] for message in messages
                     if message["content"].startswith("Earlier conversation summary"))


def test_named_summary_survives_restart_and_revision_has_no_future_context(team):
    c, path = team
    cid = c.post("/v1/conversations", json={"name": "Release"}).raise_for_status().json()["id"]
    turn_ids = seed(path, cid, [("We decided to ship flat exports.", "Noted."), *filler(9),
                              ("Still need to validate mirrored storage.", "Noted."), *filler(25)])
    # A persisted chat run has terminal tool labels but never exposes tool payloads.
    with sqlite3.connect(path) as db:
        db.execute("""INSERT INTO chat_runs(id,author,conversation_id,prompt,status,result_turn)
                      VALUES('older-run','owner',?,'Example','completed',?)""", (cid, turn_ids[0]))
        db.executemany("INSERT INTO chat_events(run_id,kind,value) VALUES('older-run','tool',?)",
                       [("list_chat_attachments · started",), ("list_chat_attachments · success",),
                        ("Do not reuse this raw tool value.",)])

    requests = []

    def transport(request):
        payload = json.loads(request.content)
        requests.append(payload["messages"])
        if payload["stream"]:
            return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"Ready"},"finish_reason":"stop"}]}\n\n')
        return httpx.Response(200, json={"choices": [{"message": {"content": "Ready"}}]})

    cfg = c.app.state.settings
    with TestClient(create_app(cfg, httpx.MockTransport(transport)), headers=c.headers) as instance:
        instance.post("/v1/session", json={"conversation_id": cid, "prompt": "What did we decide about exports?"}).raise_for_status()
    text = excerpts(requests[-1])
    assert f"[Turn {turn_ids[0]}] We decided to ship flat exports." in text
    assert "validate mirrored storage" in text and "list_chat_attachments · success" in text
    assert "raw tool value" not in text and " · started" not in text
    cached = summary(path, cid)
    assert cached is not None and cached[0] == turn_ids[20]

    with TestClient(create_app(cfg, httpx.MockTransport(transport)), headers=c.headers) as restarted:
        started = restarted.post("/v1/runs", json={
            "conversation_id": cid, "source_turn": turn_ids[19], "prompt": "Revisit the earlier decision",
        }).raise_for_status().json()
        wait_run(restarted, started["id"])
        revised = excerpts(requests[-1])
        assert "flat exports" in revised
        assert "mirrored storage" not in revised
        # Neither late turns nor the revision can replace the current checkpoint.
        assert summary(path, cid) == cached
        older = restarted.get("/v1/session", params={"conversation_id": cid, "before": turn_ids[1]}).json()
        assert older[0]["prompt"] == "We decided to ship flat exports."

        restarted.post("/v1/session", json={"conversation_id": cid, "prompt": "What's next?"}).raise_for_status()
        assert "flat exports" in excerpts(requests[-1])
        assert summary(path, cid)[0] > cached[0]
        outsider = restarted.post("/v1/users", json={"name": "Other", "confirm": True}).raise_for_status().json()
        auth = {"Authorization": "Bearer " + outsider["token"]}
        denied = restarted.post("/v1/session", headers=auth, json={"conversation_id": cid, "prompt": "Show exports"})
        assert denied.status_code == 404
        restarted.request("DELETE", f"/v1/conversations/{cid}", json={"confirm": True}).raise_for_status()
        assert summary(path, cid) is None


def test_summary_backfill_is_bounded_and_failed_turn_does_not_advance(team):
    c, path = team
    cid = c.post("/v1/conversations", json={"name": "Long history"}).raise_for_status().json()["id"]
    turn_ids = seed(path, cid, [("We decided to keep exports stable.", "Noted."), *filler(2 * BATCH)])
    cfg = c.app.state.settings

    def upstream(request):
        payload = json.loads(request.content)
        if payload["messages"][-1]["content"] == "Reject":
            return httpx.Response(400, json={})
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    with TestClient(create_app(cfg, httpx.MockTransport(upstream)), headers=c.headers) as instance:
        scope = {"conversation_id": cid}
        assert instance.post("/v1/session", json={**scope, "prompt": "Reject"}).status_code == 422
        assert summary(path, cid) is None
        instance.post("/v1/session", json={**scope, "prompt": "Carry on"}).raise_for_status()
        cached = summary(path, cid)
        assert cached[0] == turn_ids[BATCH - 1]
        assert len(json.loads(cached[1])) == 1
        instance.post("/v1/session", json={**scope, "prompt": "Continue"}).raise_for_status()
        assert summary(path, cid)[0] > cached[0]


def test_project_summary_requires_current_membership_and_stays_in_thread(team):
    c, path = team
    project = c.post("/v1/projects", json={"name": "Shared release", "confirm": True}).raise_for_status().json()["id"]
    cid = c.post("/v1/conversations", json={"name": "Work", "project_id": project}).raise_for_status().json()["id"]
    other = c.post("/v1/conversations", json={"name": "Other", "project_id": project}).raise_for_status().json()["id"]
    seed(path, cid, [("We decided to limit the rollout.", "OK."),
                     ("The next step is to renew the API key.", "OK."), *filler(16)], project=project)
    member = c.post("/v1/users", json={"name": "Member", "confirm":True}).raise_for_status().json()
    auth = {"Authorization": "Bearer " + member["token"]}
    access = f"/v1/projects/{project}/members/{member['id']}"
    sent = []

    def transport(request):
        sent.append(json.loads(request.content)["messages"])
        return httpx.Response(200, json={"choices":[{"message":{"content":"OK"}}]})

    with TestClient(create_app(c.app.state.settings, httpx.MockTransport(transport)), headers=c.headers) as client:
        message = {"prompt": "What happened?", "project_id": project, "conversation_id": cid}
        assert client.post("/v1/session", headers=auth, json=message).status_code == 404
        client.put(access, json={"confirm": True, "enabled": True}).raise_for_status()
        client.post("/v1/session", headers=auth, json=message).raise_for_status()
        text = excerpts(sent[-1])
        assert "limit the rollout" in text and "API key" not in text
        client.post("/v1/session", headers=auth, json={**message, "conversation_id": other}).raise_for_status()
        assert not excerpts(sent[-1])
        client.put(access, json={"confirm": True, "enabled": False}).raise_for_status()
        assert client.post("/v1/session", headers=auth, json=message).status_code == 404
        assert len(sent) == 2
