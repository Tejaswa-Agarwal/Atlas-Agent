import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3

from fastapi.testclient import TestClient
import httpx
from pydantic import SecretStr

from app.config import ProviderConfig, Settings
from app.main import create_app
from test_chat_runs import provider
from test_cognition import current, goal, path, result, set_mode, until
from test_managed_agents import account, create, publish


def allow(client, base):
    client.put(base + "/settings", json={"workspace_writes": True, "confirm": True}).raise_for_status()


def draft(client, base, objective="Prepare release notes", name="release.md"):
    return goal(client, base, objective, workspace_target=name)


def decision(client, base, proposal, approve=True, headers=None):
    return client.post(base + "/write-proposals/" + proposal + "/decision", headers=headers,
                       json={"confirm": True, "approve": approve})


def test_workspace_approval_survives_restart_and_replays_without_mutation(tmp_path):
    db = tmp_path / "cognition.sqlite3"
    token = SecretStr("test-local-owner-" * 3)
    policy = Settings(token, db, (ProviderConfig("fake", "https://fixture.test", "free", SecretStr("fixture")),))
    payloads = []
    content = "# Launch notes\n\nReady for review.\n"

    def respond(request):
        context = json.loads(json.loads(request.content)["messages"][-1]["content"])
        payloads.append(context)
        if context["evidence"]:
            assert context["evidence"][0]["content"] == "Workspace review applied for release.md."
            return result("finish", "The owner approved the release document.")
        assert context["workspace"] == {"name": "release.md", "current_excerpt": None}
        return result("propose_file", "Draft the release notes.", draft={"content": content})

    def controller():
        return TestClient(create_app(policy, httpx.MockTransport(respond)),
                          headers={"Authorization": "Bearer " + token.get_secret_value()})

    with controller() as c:
        aid, different = create(c), create(c, name="Another agent")
        publish(c, aid, "public")
        _, admin = account(c, "admin")
        _, member = account(c, "member")
        base = path(aid)
        old = c.put("/v1/workspace/release.md", json={"content":"Human workspace", "confirm":True})
        old.raise_for_status()
        allow(c, base)
        draft(c, base)
        set_mode(c, base, "active")
        state = until(c, base, lambda state: state["proposals"])
        pid = state["proposals"][0]["id"]
        assert state["proposals"][0]["status"] == "pending"
        assert state["files"] == []

    with controller() as c:
        assert current(c, base)["proposals"][0]["id"] == pid
        assert len(payloads) == 1
        review = base + "/write-proposals/" + pid
        assert c.get(review).raise_for_status().json()["content"] == content
        assert c.get(path(different) + "/write-proposals/" + pid).status_code == 404
        assert decision(c, path(different), pid).status_code == 404
        for actor in (admin, member):
            assert c.get(review, headers=actor).status_code == 403
            assert decision(c, base, pid, headers=actor).status_code == 403
            assert c.get(base + "/workspace/release.md", headers=actor).status_code == 403

        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: decision(c, base, pid).raise_for_status().json(), range(2)))
        assert receipts[0] == receipts[1] and receipts[0]["status"] == "applied"
        state = until(c, base, lambda state: state["goals"][0]["status"] == "complete")
        saved = c.get(base + "/workspace/release.md").raise_for_status().json()
        assert saved["revision"] == receipts[0]["revision"] == state["files"][0]["revision"]
        assert saved["content"] == content
        assert c.get(base + "/workspace/release.md?download=true").text == content
        assert c.get(path(different) + "/workspace/release.md").status_code == 404
        assert c.get("/v1/workspace/release.md").raise_for_status().json()["content"] == "Human workspace"

    with controller() as c:
        assert decision(c, base, pid).raise_for_status().json() == receipts[0]
        assert c.request("DELETE", base + "/workspace/release.md", json={
            "confirm":True, "revision":"0" * 32}).status_code == 409
        c.request("DELETE", base + "/workspace/release.md", json={"confirm":True,
                  "revision":receipts[0]["revision"]}).raise_for_status()
        assert decision(c, base, pid).raise_for_status().json() == receipts[0]
        assert c.get(base + "/workspace/release.md").status_code == 404
        with sqlite3.connect(db) as raw:
            assert raw.execute("PRAGMA foreign_key_check").fetchall() == []
            assert raw.execute("SELECT count(*) FROM cognitive_evidence WHERE content LIKE 'Workspace review applied%'").fetchone() == (1,)


def test_conflicting_drafts_and_revoked_write_grant(team):
    c, db = team

    def respond(request):
        context = json.loads(json.loads(request.content)["messages"][-1]["content"])
        if context["evidence"]:
            return result("wait", "Wait for the next release update.")
        return result("propose_file", "Prepare this draft.", draft={"content": context["objective"]})

    c.app.state.router.providers = [asyncio.run(provider("test", respond))]
    base = path(create(c))
    allow(c, base)
    old = draft(c, base, "First draft")
    new = draft(c, base, "Second draft")
    set_mode(c, base, "active")
    state = until(c, base, lambda state: len(state["proposals"]) == 2)
    ids = {item["goal_id"]: item["id"] for item in state["proposals"]}
    policy = "/v1/agent-settings/tools/files.propose?scope=installation"
    c.put(policy, json={"restricted":True,"confirm":True}).raise_for_status()
    assert decision(c, base, ids[new]).status_code == 403
    assert c.get(base + "/workspace/release.md").status_code == 404
    c.put(policy, json={"restricted":False,"confirm":True}).raise_for_status()
    # A database failure after the file UPSERT must roll back both halves of approval.
    with sqlite3.connect(db) as raw:
        raw.executescript("""CREATE TRIGGER test_receipt_failure BEFORE UPDATE ON cognitive_write_proposals
            WHEN NEW.status='applied' BEGIN SELECT raise(ABORT,'forced receipt failure'); END;""")
    assert decision(c, base, ids[new]).status_code == 409
    assert c.get(base + "/workspace/release.md").status_code == 404
    assert c.get(base + "/write-proposals/" + ids[new]).json()["status"] == "pending"
    with sqlite3.connect(db) as raw:
        raw.execute("DROP TRIGGER test_receipt_failure")
    assert decision(c, base, ids[new]).raise_for_status().json()["status"] == "applied"
    for _ in range(2):
        assert decision(c, base, ids[old]).raise_for_status().json() == {"status":"conflict","revision":None}
    assert c.get(base + "/workspace/release.md").raise_for_status().json()["content"] == "Second draft"

    edit_goal = draft(c, base, "Clarify release note")
    revised = until(c, base, lambda state: any(item["goal_id"] == edit_goal for item in state["proposals"]))
    pid = next(item["id"] for item in revised["proposals"] if item["goal_id"] == edit_goal)
    assert c.get(base + "/write-proposals/" + pid).raise_for_status().json()["original_content"] == "Second draft"
    assert decision(c, base, pid, False).raise_for_status().json()["status"] == "declined"
    assert c.get(base + "/workspace/release.md").json()["content"] == "Second draft"


def test_goal_revision_and_emergency_stop_invalidate_pending_writes(team):
    c, _ = team

    def respond(request):
        model = json.loads(json.loads(request.content)["messages"][-1]["content"])
        if "propose_file" not in model["actions"]:
            return result("wait", "Waiting for an authorized filename.")
        return result("propose_file", "Prepare an owner-reviewed draft.", draft={"content": "Release update"})

    c.app.state.router.providers = [asyncio.run(provider("test", respond))]
    base = path(create(c))
    allow(c, base)
    assert c.post(base + "/goals", json={"objective":"Draft","criterion":"Complete","workspace_target":"../outside.md",
                  "confirm":True}).status_code == 422
    gid = draft(c, base)
    set_mode(c, base, "active")
    state = until(c, base, lambda state: state["proposals"])
    pid = state["proposals"][0]["id"]
    c.put(base + "/goals/" + gid, json={"objective":"Revise the goal", "criterion":"Review only",
          "workspace_target":None, "confirm":True}).raise_for_status()
    assert decision(c, base, pid).status_code == 409
    assert c.get(base + "/write-proposals/" + pid).json()["status"] == "cancelled"
    other = draft(c, base, "Another review")
    state = until(c, base, lambda state: any(item["goal_id"] == other for item in state["proposals"]))
    new_draft = next(item["id"] for item in state["proposals"] if item["goal_id"] == other)
    set_mode(c, base, "stop")
    assert decision(c, base, new_draft).status_code == 409
    assert current(c, base)["files"] == []
