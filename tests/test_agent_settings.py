import json
import secrets
import time

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ProviderConfig, Settings
from app.main import create_app


def test_scoped_preferences_reach_provider_after_restart(tmp_path):
    token = secrets.token_urlsafe(32)
    config = Settings(SecretStr(token), tmp_path / "settings.sqlite3",
                      (ProviderConfig("fake", "https://local.test", "test", SecretStr("fixture")),))
    payloads = []

    def transport(request):
        payload = json.loads(request.content)
        payloads.append(payload)
        if payload.get("stream"):
            return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    def start():
        return TestClient(create_app(config, httpx.MockTransport(transport)), headers={"Authorization": "Bearer " + token})

    installation = "/v1/agent-settings?scope=installation"
    personal = "/v1/agent-settings?scope=personal"
    shared = {"tone": "technical", "instructions": "Use SI units.", "confirm": True}
    with start() as client:
        project_id = client.post("/v1/projects", json={"name": "Physics", "confirm": True}).json()["id"]
        project = f"/v1/agent-settings?scope=project&project_id={project_id}"
        client.put(installation, json=shared).raise_for_status()
        client.put(personal, json={**shared, "tone": None, "instructions": "Private formatting."}).raise_for_status()
        client.put(project, json={**shared, "tone": "concise", "instructions": None}).raise_for_status()

    with start() as client:
        effective = client.get(project).json()["effective"]
        assert effective == {"tone": {"source": "project", "value": "concise"},
                             "instructions": {"source": "installation", "value": "Use SI units."}}
        client.post("/v1/session", json={"prompt": "Summarize."}).raise_for_status()
        assert payloads[-1]["messages"][0] == {"role": "system", "content": "Use a precise, technical tone.\nPrivate formatting."}
        run = client.post("/v1/runs", json={"project_id": project_id, "prompt": "Summarize."}).json()["id"]
        for _ in range(150):
            status = client.get("/v1/runs/" + run).json()["status"]
            if status != "running":
                break
            time.sleep(.02)
        assert status == "completed"
        assert payloads[-1]["messages"][0] == {"role": "system", "content": "Keep replies concise and direct.\nUse SI units."}
        assert "Private formatting." not in str(payloads[-1])
        client.put(project, json={"tone": None, "instructions": None, "confirm": True}).raise_for_status()
        assert client.get(project).json()["effective"]["tone"]["source"] == "installation"
        assert "Private formatting." not in client.get("/v1/team/audit").text
        messages = [{"role": "user", "content": "Stateless request"}]
        client.post("/v1/chat", json={"messages": messages}).raise_for_status()
        assert payloads[-1]["messages"] == messages


def test_agent_settings_permissions(team):
    client, _ = team
    def user(role):
        return client.post("/v1/users", json={"name": role, "role": role, "confirm": True}).json()
    member, admin, viewer = (user(role) for role in ("member", "admin", "viewer"))
    def auth(actor):
        return {"Authorization": "Bearer " + actor["token"]}
    personal = "/v1/agent-settings?scope=personal"
    install = "/v1/agent-settings?scope=installation"
    project_id = client.post("/v1/projects", headers=auth(admin), json={"name": "Design", "confirm": True}).json()["id"]
    project = f"/v1/agent-settings?scope=project&project_id={project_id}"
    preferences = {"tone": "socratic", "instructions": "Private preference", "confirm": True}
    client.put(personal, headers=auth(member), json=preferences).raise_for_status()
    assert client.get(personal).json()["overrides"]["instructions"] is None
    assert client.put(install, headers=auth(admin), json=preferences).status_code == 403
    assert client.put(personal, headers=auth(viewer), json=preferences).status_code == 403
    assert client.get(project, headers=auth(member)).status_code == 404
    client.put(project, headers=auth(admin), json=preferences).raise_for_status()
    membership = f"/v1/projects/{project_id}/members/{member['id']}"
    client.put(membership, json={"confirm": True, "enabled": True}).raise_for_status()
    assert client.get(project, headers=auth(member)).json()["can_edit"] is False
    assert client.put(project, headers=auth(member), json=preferences).status_code == 403
    client.put(membership, json={"confirm": True, "enabled": False}).raise_for_status()
    assert client.get(project, headers=auth(member)).status_code == 404
    assert client.put(personal, json={**preferences, "instructions": "x" * 2001}).status_code == 422
    assert client.put(personal + "&project_id=wrong", json=preferences).status_code == 422


def test_schema_11_upgrade_preserves_existing_records(tmp_path):
    import asyncio
    import sqlite3
    from app.database.store import MIGRATIONS, open_database

    path = tmp_path / "upgrade.sqlite3"
    tables = ("users", "projects", "project_members", "conversations", "session_turns", "memories", "managed_providers")

    def snapshot(db):
        return {name: db.execute(f"SELECT * FROM {name} ORDER BY rowid").fetchall() for name in tables}

    with sqlite3.connect(path) as db:
        for migration in sorted(MIGRATIONS.glob("*.sql"))[:11]:
            db.executescript(migration.read_text())
        db.executescript("""
            PRAGMA user_version=11;
            INSERT INTO users(id,name,role) VALUES('member','Test member','member');
            INSERT INTO projects VALUES('project','Test project',NULL,'owner');
            INSERT INTO project_members VALUES('project','member');
            INSERT INTO conversations(id,creator,project_id,name) VALUES('thread','member','project','Test thread');
            INSERT INTO session_turns(author,project_id,conversation_id,prompt,reply)
                VALUES('member','project','thread','Test prompt','Test response');
            INSERT INTO memories(owner_id,scope,kind,content) VALUES('member','personal','fact','Test memory');
            INSERT INTO managed_providers VALUES('fixture','https://test.invalid','test',X'01020304',1);
        """)
        before = snapshot(db)

    async def upgrade():
        async with open_database(path):
            pass

    asyncio.run(upgrade())
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (12,)
        assert db.execute("SELECT count(*) FROM agent_settings").fetchone() == (0,)
        assert snapshot(db) == before
