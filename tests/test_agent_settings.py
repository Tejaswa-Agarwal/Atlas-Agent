import json
import secrets
import sqlite3
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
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

    # Reopen the installation with the exact schema that predates tool restrictions.
    with sqlite3.connect(config.database) as db:
        settings = db.execute("SELECT user_id,project_id,tone,instructions FROM agent_settings").fetchall()
        db.execute("DROP TABLE agent_settings")
        from app.database.store import MIGRATIONS
        db.executescript((MIGRATIONS / "012_agent_settings.sql").read_text())
        db.executemany("INSERT INTO agent_settings VALUES (?,?,?,?)", settings)
        db.executescript("""DROP TABLE reusable_tool_reviews; ALTER TABLE write_proposals DROP COLUMN reusable_digest; DROP TABLE agent_http_grants; DROP TABLE agent_executable_grants; DROP TABLE agent_mcp_grants; DROP TABLE agent_skill_grants; DROP TABLE executable_grants; DROP TABLE custom_http_activity; DROP TABLE custom_http_grants; DROP TABLE custom_http_tools; DROP TABLE skill_versions; DROP TABLE skill_grants; DROP TABLE skills; DROP TABLE mcp_activity; DROP TABLE mcp_grants; DROP TABLE mcp_servers; ALTER TABLE write_proposals DROP COLUMN permission; ALTER TABLE write_proposals DROP COLUMN kind; DROP TRIGGER delete_linked_chat_task; DROP TABLE job_artifact_sources; DROP TRIGGER chat_task_terminal; DROP INDEX job_chat_run; DROP TABLE job_document_exports;
            DROP TABLE job_drafts; DROP TABLE controller_execution_limits; ALTER TABLE jobs DROP COLUMN chat_run;
            ALTER TABLE jobs DROP COLUMN active_remaining; ALTER TABLE jobs DROP COLUMN paused;
            ALTER TABLE jobs DROP COLUMN retries; ALTER TABLE jobs DROP COLUMN answer_checkpoint;
            ALTER TABLE jobs DROP COLUMN permission_checkpoint;""")
        db.executescript("""DROP TABLE cognitive_route_reliability; DROP TABLE cognitive_lessons; DROP TABLE cognitive_discoveries; DROP TABLE cognitive_research_usage; DROP TABLE cognitive_topics;
            DROP TABLE cognitive_write_proposals; DROP TABLE cognitive_workspace_files; DROP TABLE cognitive_profiles; DROP TABLE cognitive_usage; DROP TABLE cognitive_activity; DROP TABLE cognitive_evidence;
            DROP TABLE cognitive_goals; DROP TABLE cognitive_policies;""")
        db.executescript("DROP TRIGGER enqueue_scheduled_run; DROP INDEX schedule_managed_agent; DROP INDEX jobs_managed_agent; ALTER TABLE job_schedules DROP COLUMN agent_id; ALTER TABLE jobs DROP COLUMN agent_id; DROP TABLE agent_memories; DROP INDEX conversations_agent; ALTER TABLE conversations DROP COLUMN agent_id; DROP TABLE agent_daily_usage; DROP TABLE agent_default; DROP TABLE agent_access; DROP TABLE agents; DROP TABLE conversation_summaries; DROP TABLE memory_pending; DROP TABLE chat_document_sections; DROP TABLE chat_document_search; DROP TABLE chat_document_index; DROP TABLE chat_artifact_parts; ALTER TABLE chat_artifacts DROP COLUMN size; DROP TABLE memory_automatic; DROP TABLE memory_preferences; DROP TABLE chat_file_parts; ALTER TABLE chat_files DROP COLUMN size; DROP TABLE agent_documents; DROP TABLE chat_artifacts; DROP TABLE provider_sampling; DROP TABLE discord_link_challenges; DROP TABLE discord_integration; DROP TABLE execution_limits; DROP TABLE tool_restrictions; PRAGMA user_version=12;")
        jobs_schema = (MIGRATIONS / "005_jobs.sql").read_text()
        start_trigger = jobs_schema.index("CREATE TRIGGER enqueue_scheduled_run")
        end_trigger = jobs_schema.index("CREATE TABLE job_tool_calls")
        db.executescript(jobs_schema[start_trigger:end_trigger])
    with start() as client:
        assert client.get(personal).json()["tools"]["clock.read"] == []
        effective = client.get(project).json()["effective"]
        assert effective == {"tone": {"source": "project", "value": "concise"},
                             "instructions": {"source": "installation", "value": "Use SI units."},
                             "name": {"source": "builtin", "value": None},
                             "purpose": {"source": "builtin", "value": None}}
        client.post("/v1/session", json={"prompt": "Summarize."}).raise_for_status()
        first = payloads[-1]["messages"][0]
        assert first["role"] == "system"
        assert "- **Name:** Atlas" in first["content"]
        assert first["content"].endswith("# SOUL.md\n\nUse a precise, technical tone.\n\nPrivate formatting.")
        run = client.post("/v1/runs", json={"project_id": project_id, "prompt": "Summarize."}).json()["id"]
        for _ in range(150):
            status = client.get("/v1/runs/" + run).json()["status"]
            if status != "running":
                break
            time.sleep(.02)
        assert status == "completed"
        assert payloads[-1]["messages"][0]["content"].endswith(
            "# SOUL.md\n\nKeep replies concise and direct.\n\nUse SI units.")
        assert "Private formatting." not in str(payloads[-1])
        client.put(project, json={"tone": None, "instructions": None, "confirm": True}).raise_for_status()
        assert client.get(project).json()["effective"]["tone"]["source"] == "installation"
        assert "Private formatting." not in client.get("/v1/team/audit").text
        messages = [{"role": "user", "content": "Stateless request"}]
        client.post("/v1/chat", json={"messages": messages}).raise_for_status()
        assert payloads[-1]["messages"] == messages


def test_identity_shared_by_web_discord_and_agent_jobs(tmp_path):
    import discord

    from app.interfaces.discord_bot import AtlasBot

    payloads = []

    def transport(request):
        payload = json.loads(request.content)
        payloads.append(payload)
        if payload.get("stream"):
            return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    token = secrets.token_urlsafe(32)
    cfg = Settings(SecretStr(token), tmp_path / "identity.sqlite3",
                   (ProviderConfig("fake", "https://local.test", "test", SecretStr("fixture")),))
    installation = "/v1/agent-settings?scope=installation"
    personal = "/v1/agent-settings?scope=personal"
    identity = "/v1/agent-settings/identity"
    baseline = {"tone": None, "instructions": None, "confirm": True}
    with TestClient(create_app(cfg, httpx.MockTransport(transport)), headers={"Authorization": "Bearer " + token}) as c:
        project_id = c.post("/v1/projects", json={"name": "Writing", "confirm": True}).raise_for_status().json()["id"]
        project = "/v1/agent-settings?scope=project&project_id=" + project_id
        member = c.post("/v1/users", json={"name": "Writer", "discord_id": "111",
                                          "confirm": True}).raise_for_status().json()
        headers = {"Authorization": "Bearer " + member["token"]}
        assert c.get(identity, headers=headers, params={"project_id": project_id}).status_code == 404
        assert c.put(installation, headers=headers, json={**baseline, "name": "unauthorized"}).status_code == 403
        assert c.put(personal, json={**baseline, "name": "First\nSecond"}).status_code == 422
        c.put(installation, json={**baseline, "name": "Compass", "purpose": "Support the installation."}).raise_for_status()
        c.put(personal, headers=headers, json={**baseline, "name": "Notebook",
                                               "purpose": "Private purpose."}).raise_for_status()
        c.put(project, json={**baseline, "purpose": "Review project drafts.", "tone": "concise"}).raise_for_status()

        # Older clients updating tone alone leave the optional identity fields intact.
        c.put(personal, headers=headers, json={**baseline, "tone": "technical"}).raise_for_status()
        assert c.get(identity, headers=headers).json() == {"name": "Notebook"}
        c.put(f"/v1/projects/{project_id}/members/{member['id']}",
              json={"confirm": True, "enabled": True}).raise_for_status()
        assert c.get(identity, headers=headers, params={"project_id": project_id}).json() == {"name": "Compass"}

        identity_file = "/v1/agent-settings/documents/IDENTITY.md"
        soul_file = "/v1/agent-settings/documents/SOUL.md"
        private_file = c.get(identity_file, params={"scope": "personal"}, headers=headers).raise_for_status()
        assert private_file.headers["content-disposition"] == 'attachment; filename="IDENTITY.md"'
        assert private_file.headers["cache-control"] == "no-store"
        assert "- **Name:** Notebook" in private_file.text
        assert "## Purpose\n\nPrivate purpose." in private_file.text
        shared_soul = c.get(soul_file, params={"scope": "project", "project_id": project_id}, headers=headers)
        assert shared_soul.text == "# SOUL.md\n\nKeep replies concise and direct.\n"
        assert "Notebook" not in c.get(identity_file, params={"scope": "installation"}).text

        c.post("/v1/session", headers=headers, json={"prompt": "Private chat"}).raise_for_status()
        first = payloads[-1]["messages"][0]
        assert first["role"] == "system"
        assert "A provider or model name describes the inference engine" in first["content"]
        assert private_file.text in first["content"]
        assert first["content"].endswith("# SOUL.md\n\nUse a precise, technical tone.")
        personal_prompt = first["content"]

        async def discord_chat(prompt, expected):
            interaction = SimpleNamespace(user=SimpleNamespace(id=111), guild_id=None, channel_id=1,
                                          channel=MagicMock(spec=discord.DMChannel), response=AsyncMock(), followup=AsyncMock())
            async with AtlasBot(c.app.state) as bot:
                await bot.tree.get_command("atlas").callback(interaction, prompt, False)
            assert interaction.followup.send.await_args.args[0] == expected

        c.portal.call(discord_chat, "Discord chat", "ok")
        assert payloads[-1]["messages"][0]["content"] == personal_prompt

        rid = c.post("/v1/runs", headers=headers, json={"prompt": "Project chat", "project_id": project_id}).raise_for_status().json()["id"]
        jid = c.post("/v1/jobs", headers=headers, json={"prompt": "Project job", "project_id": project_id}).raise_for_status().json()["id"]
        for path, expected in ((f"/v1/runs/{rid}", "completed"), (f"/v1/jobs/{jid}", "succeeded")):
            for _ in range(250):
                if c.get(path, headers=headers).raise_for_status().json()["status"] == expected:
                    break
                time.sleep(.02)
            else:
                pytest.fail(f"{path} did not reach {expected}")
        for prompt in ("Project chat", "Project job"):
            messages = next(p["messages"] for p in payloads if p["messages"][-1]["content"] == prompt)
            system, = [m["content"] for m in messages if m["role"] == "system"]
            assert "Notebook" not in system and "Private purpose." not in system
            assert "- **Name:** Compass" in system
            assert "## Purpose\n\nReview project drafts." in system
            assert system.endswith(shared_soul.text.rstrip())

        before = len(payloads)
        direct = c.post("/v1/session", headers=headers, json={"prompt": "WHO are you?"}).raise_for_status().json()
        assert (direct["reply"], direct["provider"], direct["model"]) == (
            "I’m Notebook, your Atlas assistant.", "atlas", "identity")
        run = c.post("/v1/runs", headers=headers, json={
            "prompt": "what is your name", "project_id": project_id,
        }).raise_for_status().json()["id"]
        for _ in range(150):
            result = c.get(f"/v1/runs/{run}", headers=headers).raise_for_status().json()
            if result["status"] == "completed":
                break
            time.sleep(.02)
        assert result["status"] == "completed"
        assert [(event["kind"], event["value"]) for event in result["events"]] == [
            ("text", "I’m Compass, your Atlas assistant."),
        ]
        assert c.get("/v1/session", params={"project_id": project_id}, headers=headers).json()[-1]["reply"] == (
            "I’m Compass, your Atlas assistant.")
        c.portal.call(discord_chat, "Who are you?", "I’m Notebook, your Atlas assistant.")
        intro_job = c.post("/v1/jobs", headers=headers, json={
            "prompt": "Introduce yourself.", "project_id": project_id,
        }).raise_for_status().json()["id"]
        for _ in range(250):
            job = c.get(f"/v1/jobs/{intro_job}", headers=headers).raise_for_status().json()
            if job["status"] == "succeeded":
                break
            time.sleep(.02)
        assert job["status"] == "succeeded"
        assert job["result"] == {
            "provider": "atlas", "model": "identity", "reply": "I’m Compass, your Atlas assistant.",
        }
        assert len(payloads) == before
        c.post("/v1/session", headers=headers, json={"prompt": "What model are you?"}).raise_for_status()
        assert len(payloads) == before + 1

        c.put(personal, headers=headers, json={**baseline, "name": None}).raise_for_status()
        assert c.get(identity, headers=headers).json() == {"name": "Compass"}
        assert c.get(personal, headers=headers).json()["effective"]["purpose"]["value"] == "Private purpose."
        assert "Private purpose." not in c.get("/v1/team/audit").text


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
    assert client.get(project.replace("?", "/documents/SOUL.md?"), headers=auth(member)).status_code == 404
    client.put(project, headers=auth(admin), json=preferences).raise_for_status()
    membership = f"/v1/projects/{project_id}/members/{member['id']}"
    client.put(membership, json={"confirm": True, "enabled": True}).raise_for_status()
    assert client.get(project, headers=auth(member)).json()["can_edit"] is False
    assert client.put(project, headers=auth(member), json=preferences).status_code == 403
    client.put(membership, json={"confirm": True, "enabled": False}).raise_for_status()
    assert client.get(project, headers=auth(member)).status_code == 404
    assert client.get(project.replace("?", "/documents/SOUL.md?"), headers=auth(member)).status_code == 404
    assert client.put(personal, json={**preferences, "instructions": "x" * 2001}).status_code == 422
    assert client.put(personal + "&project_id=wrong", json=preferences).status_code == 422


def test_schema_11_upgrade_preserves_existing_records(tmp_path):
    import asyncio
    from app.database.store import MIGRATIONS, open_database

    path = tmp_path / "upgrade.sqlite3"
    tables = ("users", "projects", "project_members", "conversations", "session_turns", "memories", "managed_providers")
    columns = "id,creator,project_id,name,archived,preferred_provider,preferred_model"

    def snapshot(db):
        return {
            name: db.execute(f"SELECT {columns if name == 'conversations' else '*'} FROM {name} ORDER BY rowid").fetchall()
            for name in tables
        }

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
        assert db.execute("PRAGMA user_version").fetchone() == (47,)
        assert db.execute("SELECT count(*) FROM agent_settings").fetchone() == (0,)
        assert snapshot(db) == before


def test_tool_policy_scope_and_membership(team):
    c, _ = team
    member = c.post("/v1/users", json={"name": "Member", "confirm": True}).json()
    auth = {"Authorization": "Bearer " + member["token"]}
    project = c.post("/v1/projects", json={"name": "Shared", "confirm": True}).json()["id"]
    private = "?scope=personal"
    shared = "?scope=project&project_id=" + project
    base = "/v1/agent-settings"
    tool = base + "/tools/clock.read"
    block = {"restricted": True, "confirm": True}
    c.put(tool + private, json=block, headers=auth).raise_for_status()
    assert c.get(base + private).json()["tools"]["clock.read"] == []
    assert c.get(base + private, headers=auth).json()["tools"]["clock.read"] == ["personal"]
    assert c.get(base + shared, headers=auth).status_code == 404
    c.put(f"/v1/projects/{project}/members/{member['id']}", json={"confirm": True, "enabled": True}).raise_for_status()
    assert c.get(base + shared, headers=auth).json()["tools"]["clock.read"] == []
    assert c.put(tool + shared, json=block, headers=auth).status_code == 403
    c.put(tool + shared, json=block).raise_for_status()
    c.put(tool + "?scope=installation", json=block).raise_for_status()
    c.put(tool + shared, json={**block, "restricted": False}).raise_for_status()
    assert c.get(base + shared, headers=auth).json()["tools"]["clock.read"] == ["installation"]
    assert c.put(base + "/tools/unknown" + private, json=block).status_code == 422
    assert "role" in c.get(base + private, headers=auth).json()["tools"]["system.read"]


def test_revocation_between_provider_request_and_tool_dispatch(tmp_path):
    token = secrets.token_urlsafe(32)
    config = Settings(SecretStr(token), tmp_path / "policy.db",
                      (ProviderConfig("fake", "https://local.test", "test", SecretStr("fixture")),),
                      tool_permissions=frozenset({"files.propose"}))
    headers = {"Authorization": "Bearer " + token}
    calls = []
    async def model(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if len(calls) == 1:
            assert [tool["function"]["name"] for tool in payload["tools"]] == ["file_write"]
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://atlas") as admin:
                response = await admin.put("/v1/agent-settings/tools/files.propose?scope=personal",
                                           headers=headers, json={"restricted": True, "confirm": True})
                response.raise_for_status()
            message = {"tool_calls": [{"id":"proposal","type":"function","function":{
                "name":"file_write","arguments":json.dumps({"name":"sample.txt","content":"example"})}}]}
        else:
            assert not payload.get("tools")
            assert json.loads(payload["messages"][-1]["content"])["outcome"] == "denied"
            message = {"content":"Tool denied."}
        return httpx.Response(200, json={"choices":[{"message":message}]})

    app = create_app(config, httpx.MockTransport(model))
    with TestClient(app, headers=headers) as c:
        c.post("/v1/session", json={"prompt":"Create a file", "use_tools":True}).raise_for_status()
        assert len(calls) == 2
        assert c.get("/v1/write-proposals").json() == []
        assert c.get("/v1/agent-settings?scope=personal").json()["tools"]["clock.read"] == ["server"]


def test_execution_limit_precedence_and_live_revocation(tmp_path):
    token = secrets.token_urlsafe(32)
    config = Settings(SecretStr(token), tmp_path / "limits.db",
                      (ProviderConfig("fake", "https://local.test", "test", SecretStr("fixture")),))
    auth = {"Authorization": "Bearer " + token}
    path = "/v1/agent-settings"
    calls = []

    async def model(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if len(calls) == 1:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://atlas") as admin:
                changed = await admin.put(path + "/limits?scope=personal", headers=auth,
                                          json={"turns": 1, "calls": 0, "confirm": True})
                changed.raise_for_status()
            message = {"tool_calls": [{"id": "clock", "type": "function",
                                       "function": {"name": "utc_now", "arguments": "{}"}}]}
        else:
            assert not payload.get("tools")
            message = {"content": "No tools needed."}
        return httpx.Response(200, json={"choices": [{"message": message}]})

    app = create_app(config, httpx.MockTransport(model))
    with TestClient(app, headers=auth) as c:
        save = path + "/limits?scope="
        c.put(save + "installation", json={"turns": 3, "calls": 4, "confirm": True}).raise_for_status()
        member = c.post("/v1/users", json={"name": "Member", "confirm": True}).json()
        member_auth = {"Authorization": "Bearer " + member["token"]}
        assert c.put(save + "installation", headers=member_auth,
                     json={"turns": 1, "calls": 0, "confirm": True}).status_code == 403
        c.put(save + "personal", json={"turns": 8, "calls": None, "confirm": True}).raise_for_status()
        view = c.get(path + "?scope=personal").json()["limits"]
        assert view["interactive"]["turns"] == {"value": 3, "source": "installation"}
        assert c.put(save + "personal", json={"turns": 25, "calls": None, "confirm": True}).status_code == 422
        assert c.post("/v1/session", json={"prompt": "Check the clock", "use_tools": True}).status_code == 422
        assert len(calls) == 1
        project_id = c.post("/v1/projects", json={"name": "Shared", "confirm": True}).json()["id"]
        project = "project&project_id=" + project_id
        view = c.get(path + "?scope=" + project).json()["limits"]
        assert view["jobs"]["calls"] == {"value": 4, "source": "installation"}
        c.put(save + project, json={"turns": 2, "calls": None, "confirm": True}).raise_for_status()
        view = c.get(path + "?scope=" + project).json()["limits"]
        assert view["interactive"]["turns"] == {"value": 2, "source": "project"}
        assert c.post("/v1/session", json={"prompt": "Reply", "use_tools": True}).is_success
