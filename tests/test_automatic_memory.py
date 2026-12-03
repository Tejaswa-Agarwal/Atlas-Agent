from dataclasses import replace

import httpx

from fastapi.testclient import TestClient

from app.main import create_app
from app.memory import automatic
from app.memory.context import compact, route_budget
from app.config import GROQ_ROUTE, ProviderConfig
from pydantic import SecretStr


def test_memory_capture_update_pause_retrieval_and_restart(team):
    client, db = team
    setup = {**automatic.DEFAULTS, "enabled": True, "confirm": True}
    client.put("/v1/memories/settings", json=setup).raise_for_status()
    settings = client.app.state.settings
    for prompt in ("My preferred editor is Vim.", "My preferred editor is vim.",
                   "My preferred editor is Helix.", "I prefer my password sample.",
                   "I prefer Bash just this once.", "What is the best editor?"):
        client.post("/v1/session", json={"prompt": prompt}).raise_for_status()
    note, = client.get("/v1/memories").json()
    assert note["content"] == "My preferred editor is Helix."
    assert note["category"] == "user" and note["source_turn"] is not None
    mid = note["id"]
    assert not client.get("/v1/memories?q=Vim").json()
    assert client.get("/v1/memories?q=Helix").json()[0]["id"] == mid
    member = client.post("/v1/users", json={"name":"Other", "confirm":True}).raise_for_status().json()
    auth = {"Authorization": "Bearer " + member["token"]}
    assert client.get("/v1/memories", headers=auth).json() == []
    assert client.put(f"/v1/memories/{mid}/activity", headers=auth,
                      json={"active": False, "confirm": True}).status_code == 404
    client.put(f"/v1/memories/{mid}/activity", json={"active": False, "confirm": True}).raise_for_status()
    async def check():
        assert not await automatic.store.retrieve(client.app.state.db, "owner", None, ["personal"], "editor", 4, context=True)
    client.portal.call(check)
    client.put(f"/v1/memories/{mid}", json={"kind": "preference", "content": "Editor: manually reviewed"}).raise_for_status()
    client.put(f"/v1/memories/{mid}/activity", json={"active": True, "confirm": True}).raise_for_status()
    client.post("/v1/session", json={"prompt": "My preferred editor is Nano."}).raise_for_status()
    with TestClient(create_app(replace(settings, database=db)), headers=client.headers) as restarted:
        assert restarted.get("/v1/memories/settings").json()["enabled"]
        saved, = restarted.get("/v1/memories").json()
        assert saved["content"] == "Editor: manually reviewed"
        assert saved["active"] is True and saved["id"] == mid


def test_project_capture_and_compaction(team):
    client, _ = team
    client.put("/v1/memories/settings", json={**automatic.DEFAULTS, "enabled":True,"confirm":True}).raise_for_status()
    project = client.post("/v1/projects", json={"name":"Road test","confirm":True}).raise_for_status().json()["id"]
    for prompt in ("I prefer quiet replies.", "We decided to retain CSV exports."):
        client.post("/v1/session", json={"prompt":prompt,"project_id":project}).raise_for_status()
    assert client.get("/v1/memories").json() == []
    note, = client.get("/v1/memories", params={"scope":"project", "project_id":project}).json()
    assert note["category"] == "project" and "CSV exports" in note["content"]
    older = {"prompt": "We decided to retain CSV exports.", "reply": "The next step is validating reports. " + "x" * 2800}
    recent = {"prompt": "What is the current status?", "reply": "The work is ongoing."}
    summary, turns = compact([older, recent], 1200)
    assert "retain CSV exports" in summary and "next step" in summary
    assert turns == [(recent["prompt"], recent["reply"])]
    config = ProviderConfig("groq", *GROQ_ROUTE, SecretStr("fixture"), max_tokens=1024)
    assert route_budget([config]) == 130048


def test_batched_capture_recovers_pending_turns_after_restart(team):
    client, db = team
    configured = {**automatic.DEFAULTS, "enabled": True, "frequency": 2, "confirm": True}
    client.put("/v1/memories/settings", json=configured).raise_for_status()
    client.post("/v1/session", json={"prompt": "I prefer quiet notifications."}).raise_for_status()
    assert client.get("/v1/memories").json() == []
    cfg = client.app.state.settings
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={
        "choices": [{"message": {"content": "Noted"}}],
    }))
    with TestClient(create_app(replace(cfg, database=db), transport), headers=client.headers) as restarted:
        restarted.post("/v1/session", json={"prompt": "My long-term goal is learning Italian."}).raise_for_status()
        assert {note["category"] for note in restarted.get("/v1/memories").json()} == {"user", "core"}
        restarted.post("/v1/session", json={"prompt": "My default editor is Helix."}).raise_for_status()
        restarted.put("/v1/memories/settings", json={**configured, "enabled": False}).raise_for_status()
        restarted.put("/v1/memories/settings", json=configured).raise_for_status()
        for _ in range(2):
            restarted.post("/v1/session", json={"prompt": "Hello again."}).raise_for_status()
        assert not restarted.get("/v1/memories?q=Helix").json()
