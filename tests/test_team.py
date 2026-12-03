import asyncio
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.database.store import open_database
from app.interfaces.discord_bot import AtlasBot


def headers(token):
    return {"Authorization": "Bearer " + token}


def user(client, name, role="member", discord_id=None):
    result = client.post("/v1/users", json={"confirm": True, "name": name, "role": role, "discord_id": discord_id})
    assert result.status_code == 201, result.text
    return result.json()


def test_isolation_and_role_enforcement(team):
    c, db = team
    a = user(c, "Alice", discord_id="111")
    b = user(c, "Bob")
    ah, bh = headers(a["token"]), headers(b["token"])
    pid = c.post("/v1/projects", json={"confirm": True, "name": "Atlas"}).json()["id"]
    membership = f"/v1/projects/{pid}/members/{a['id']}"
    assert c.put(membership, json={"enabled": True}, headers=ah).status_code == 422
    assert c.put(membership, json={"enabled": True, "confirm": True}, headers=ah).status_code == 403
    assert c.put(membership, json={"enabled": True, "confirm": True}).status_code == 200
    assert c.post("/v1/session", headers=ah, json={"prompt":"private"}).status_code == 200
    assert c.post("/v1/session", headers=ah, json={"prompt":"project", "project_id":pid}).status_code == 200
    assert c.get("/v1/session", headers=bh).json() == []
    assert c.get("/v1/session").json() == []
    assert c.get("/v1/session", headers=ah).json()[0]["prompt"] == "private"
    assert [t["prompt"] for t in c.get("/v1/session", params={"project_id":pid}).json()] == ["project"]
    assert c.get("/v1/session", params={"project_id":pid}, headers=bh).status_code == 404
    assert c.get("/v1/projects", headers=bh).json() == []
    assert c.post("/v1/session", headers=bh, json={"prompt":"project", "project_id":pid}).status_code == 404
    assert c.put(f"/v1/users/{a['id']}/role", json={"role":"viewer","confirm":True}).status_code == 200
    assert c.post("/v1/session", headers=ah, json={"prompt":"hello"}).status_code == 403
    assert c.post("/v1/chat", headers=ah, json={"messages":[{"role":"user","content":"hi"}]}).status_code == 403
    assert c.get("/v1/session", params={"project_id":pid}, headers=ah).status_code == 200
    assert c.put(membership, json={"enabled":False,"confirm":True}).status_code == 200
    assert c.get("/v1/session", params={"project_id":pid}, headers=ah).status_code == 404
    assert c.get("/v1/team/audit").json()[0]["action"] == "remove"
    assert c.get("/v1/team/audit", headers=bh).status_code == 403
    with sqlite3.connect(db) as conn:
        assert a["token"] not in str(conn.execute("SELECT * FROM users").fetchall())


def test_admin_boundaries(team):
    c,_ = team
    admin = headers(user(c, "Admin", "admin")["token"])
    member = user(c, "Member", discord_id="111")
    assert c.post("/v1/users", headers=admin, json={"confirm":True,"name":"Peer","role":"admin"}).status_code == 403
    assert c.post("/v1/users", headers=admin, json={"confirm":True,"name":"Collision","discord_id":"111"}).status_code == 409
    project = c.post("/v1/projects", json={"confirm":True,"name":"Private"}).json()["id"]
    assert c.put(f"/v1/projects/{project}/members/{member['id']}", headers=admin,
                 json={"confirm":True,"enabled":True}).status_code == 404


def test_discord_slash_command(team):
    c,_ = team
    a = user(c, "Alice", discord_id="111")
    pid = c.post("/v1/projects", json={"confirm":True,"name":"Shared","discord_channel":"222"}).json()["id"]
    async def invoke(uid, channel, guild, prompt):
        import discord
        from unittest.mock import MagicMock
        interaction = SimpleNamespace(user=SimpleNamespace(id=uid), guild_id=guild, channel_id=channel,
                                      channel=MagicMock(spec=discord.DMChannel), response=AsyncMock(), followup=AsyncMock())
        async with AtlasBot(c.app.state) as bot:
            await bot.tree.get_command("atlas").callback(interaction, prompt, False)
        interaction.response.defer.assert_awaited_once()
        args = interaction.followup.send.await_args
        assert args.kwargs["ephemeral"] == (guild is not None)
        return args.args[0]

    assert c.portal.call(invoke,111,113,None,"DM") == "DM"
    assert c.portal.call(invoke,112,222,10,"hidden") == "Unrecognized identity"
    assert c.portal.call(invoke,111,222,10,"hidden") == "Session not found"
    c.put(f"/v1/projects/{pid}/members/{a['id']}",json={"confirm":True,"enabled":True})
    assert c.portal.call(invoke,111,222,10,"guild") == "guild"
    assert c.get("/v1/session",headers=headers(a["token"])).json()[0]["prompt"] == "DM"
    assert c.get("/v1/session",params={"project_id":pid}).json()[0]["prompt"] == "guild"


def test_upgrade_v1(tmp_path):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        migration = Path(__file__).resolve().parents[1] / "migrations/001_requests.sql"
        db.executescript(migration.read_text())
        db.execute("INSERT INTO chat_requests(id,outcome,duration_ms) VALUES('old','success',3)")
        db.execute("PRAGMA user_version=1")
    async def upgrade():
        async with open_database(path):
            pass
    asyncio.run(upgrade())
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (15,)
        assert db.execute("SELECT id FROM chat_requests").fetchone() == ("old",)
        assert db.execute("SELECT role FROM users").fetchone() == ("owner",)


def test_concurrent_sessions_and_context(team):
    from app.core.team import User
    c,_ = team
    people = [User(user(c, name)["id"], "member") for name in ("Alice", "Bob")]
    async def exercise():
        async def generate(messages, tools):
            await asyncio.sleep(0.01)
            return SimpleNamespace(reply="|".join(m.content for m in messages if m.role == "user"))
        service = c.app.state.team
        async def ask(actor, prompt):
            return await service.converse(actor, None, prompt, False, generate)
        replies = await asyncio.gather(ask(people[0], "first"), ask(people[0], "second"), ask(people[1], "private"))
        assert [r.reply for r in replies] == ["first","first|second","private"]
    c.portal.call(exercise)


def test_revocation_during_generation(team):
    from fastapi import HTTPException
    from app.core.team import User
    c,_ = team
    uid = user(c, "Alice")["id"]
    pid = c.post("/v1/projects", json={"name":"Project","confirm":True}).json()["id"]
    c.put(f"/v1/projects/{pid}/members/{uid}", json={"enabled":True,"confirm":True})
    async def exercise():
        service = c.app.state.team
        async def generate(messages, tools):
            await service.membership(User("owner","owner"), pid, uid, False)
            return SimpleNamespace(reply="private result")
        with pytest.raises(HTTPException) as exc:
            await service.converse(User(uid,"member"), pid, "hello", False, generate)
        assert exc.value.status_code == 403
        assert await service.history("owner", pid) == []
    c.portal.call(exercise)
