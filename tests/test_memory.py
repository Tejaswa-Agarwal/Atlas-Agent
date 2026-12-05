import sqlite3
from types import SimpleNamespace

import pytest

from app.api import team as team_api
from app.memory.store import extract


def member(client, name, role="member"):
    response = client.post("/v1/users", json={"name": name, "role": role, "confirm": True})
    response.raise_for_status()
    data = response.json()
    return data["id"], {"Authorization": "Bearer " + data["token"]}


def save(client, headers, content, scope="personal", **fields):
    return client.post("/v1/memories", headers=headers,
                       json={"content": content, "scope": scope, **fields})


def test_scope_enforcement_and_forgetting(team):
    client, _ = team
    uid, alice = member(client, "Alice")
    _, bob = member(client, "Bob")
    _, viewer = member(client, "Viewer", "viewer")
    project = client.post("/v1/projects", json={"name":"P","confirm":True}).json()["id"]
    membership = f"/v1/projects/{project}/members/{uid}"
    client.put(membership, json={"enabled":True,"confirm":True}).raise_for_status()
    item = save(client, alice, "saffron personal").json()["id"]
    assert item == save(client, alice, "saffron personal").json()["id"]
    project_note = save(client, alice, "saffron project", "project", project_id=project).json()["id"]
    assert save(client, alice, "saffron team", "team").status_code == 403
    assert save(client, {}, "saffron team", "team").is_success
    assert save(client, viewer, "saffron viewer").status_code == 403
    for who in (bob, {}):
        assert client.get("/v1/memories?q=saffron", headers=who).json() == []
        assert client.delete(f"/v1/memories/{item}?confirm=true", headers=who).status_code == 404
    assert client.get("/v1/memories?scope=team&q=saffron", headers=viewer).json()[0]["content"] == "saffron team"
    params = {"scope":"project","project_id":project,"q":"saffron"}
    assert client.get("/v1/memories",params=params,headers=alice).json()[0]["id"] == project_note
    assert client.get("/v1/memories",params=params,headers=bob).status_code == 404
    assert save(client,bob,"hidden","project",project_id=project).status_code == 403
    client.put(membership,json={"enabled":False,"confirm":True}).raise_for_status()
    assert client.get("/v1/memories",params=params,headers=alice).status_code == 404
    assert client.delete(f"/v1/memories/{project_note}?confirm=true",headers=alice).status_code == 404
    assert client.delete(f"/v1/memories/{item}",headers=alice).status_code == 422
    assert client.delete(f"/v1/memories/{item}?confirm=true",headers=alice).is_success
    assert client.get("/v1/memories?q=saffron",headers=alice).json() == []


def test_context_beyond_history_and_no_cross_scope(team, monkeypatch):
    client, _ = team
    uid, alice = member(client, "Alice")
    _, bob = member(client, "Bob")
    pid = client.post("/v1/projects",json={"name":"Test","confirm":True}).json()["id"]
    client.put(f"/v1/projects/{pid}/members/{uid}",json={"enabled":True,"confirm":True}).raise_for_status()
    calls = []
    async def inspect(state, messages, tools, **scope):
        calls.append(messages)
        return SimpleNamespace(request_id="test",provider="free",model="free",reply="OK")
    monkeypatch.setattr(team_api,"generate",inspect)
    def chat(who, prompt, project=None):
        client.post("/v1/session",headers=who,json={"prompt":prompt,"project_id":project}).raise_for_status()
        assert calls[-1][0].role == "system"
        assert "- **Name:** Atlas" in calls[-1][0].content
        return [m.content for m in calls[-1][1:]]

    chat(alice,"Preference: Orchid prefers tea")
    chat(alice,"Decision: Orchid ships Friday",pid)
    save(client,{},"Orchid team glossary","team").raise_for_status()
    for i in range(16):
        chat(alice,f"Ordinary turn {i}")
    recalled = chat(alice,"What about Orchid?")
    assert "Orchid prefers tea" in recalled[0] and "Orchid team glossary" in recalled[0]
    assert all("ships Friday" not in s for s in recalled)
    assert "Preference: Orchid prefers tea" not in recalled
    shared = chat(alice,"What about Orchid?",pid)
    assert "ships Friday" in shared[0] and not any("prefers tea" in s for s in shared)
    other = chat(bob,"What about Orchid?")
    assert "team glossary" in other[0] and not any("prefers tea" in s or "ships Friday" in s for s in other)
    assert len(client.get("/v1/memories",headers=alice).json()) == 1
    assert client.post("/v1/session",headers=alice,json={"prompt":"Remember:"}).status_code == 422


def test_memory_persists_after_restart(team):
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from app.main import create_app

    client, path = team
    _, alice = member(client, "Alice")
    save(client,alice,"Café budget").raise_for_status()
    config = replace(client.app.state.settings, database=path)
    with TestClient(create_app(config)) as restarted:
        result = restarted.get("/v1/memories",params={"q":'cafe" ) OR *'},headers=alice)
        assert result.json()[0]["content"] == "Café budget"
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (32,)


@pytest.mark.parametrize("prefix,kind",[("Remember","fact"),("Preference","preference"),("Result","result"),
                                        ("Summary","summary"),("Decision","decision")])
def test_selective_extraction(prefix,kind):
    assert extract(f"{prefix}:   A note") == (kind,"A note")
    assert extract("We discussed a preference: blue") is None


def test_capture_and_turn_rollback_together(team):
    client, path = team
    # Simulate a storage failure after the session insert and before the memory insert.
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TRIGGER simulate_failure BEFORE INSERT ON memories BEGIN
                      SELECT RAISE(ABORT, 'interrupted write'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="interrupted write"):
        client.post("/v1/session", json={"prompt":"Remember: atomic note"})
    assert client.get("/v1/session").json() == []
    assert client.get("/v1/memories").json() == []


def test_v2_upgrade_retains_transcript_without_backfill(tmp_path):
    import asyncio
    from app.database.store import MIGRATIONS, open_database

    path = tmp_path / "v2.sqlite3"
    with sqlite3.connect(path) as db:
        for name in ("001_requests.sql", "002_team.sql"):
            db.executescript((MIGRATIONS / name).read_text())
        db.execute("INSERT INTO session_turns(author,prompt,reply) VALUES('owner','Remember: old note','ok')")
        db.execute("PRAGMA user_version=2")

    async def migrate():
        async with open_database(path):
            pass
    asyncio.run(migrate())
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT prompt FROM session_turns").fetchone() == ("Remember: old note",)
        assert db.execute("SELECT count(*) FROM memories").fetchone() == (0,)
        assert db.execute("PRAGMA user_version").fetchone() == (32,)


def test_memory_archive_update_and_scope_authorization(team):
    c, _ = team
    member = c.post("/v1/users",json={"name":"Member","confirm":True}).json()
    auth = {"Authorization":"Bearer "+member["token"]}
    initial = {"kind":"fact","content":"original keyword"}
    ident = c.post("/v1/memories",json=initial).json()["id"]
    edited = {"kind":"decision","content":"revised statement"}
    assert c.put(f"/v1/memories/{ident}",json=edited,headers=auth).status_code == 404
    c.put(f"/v1/memories/{ident}",json=edited).raise_for_status()
    assert c.get("/v1/memories?q=original").json() == []
    assert c.get("/v1/memories?q=revised").json()[0]["kind"] == "decision"
    archive = c.get("/v1/memories/export").json()
    assert archive == {"memories":[edited]}
    assert c.get("/v1/memories/export",headers=auth).json() == {"memories":[]}
    c.post("/v1/memories/import",json=archive,headers=auth).raise_for_status()
    assert c.get("/v1/memories",headers=auth).json()[0]["owner_id"] == member["id"]
    assert c.post("/v1/memories/import?scope=team",json=archive,headers=auth).status_code == 403
    assert c.post("/v1/memories/import",json={"memories":[initial,{"content":"bad\x00"}]}).status_code == 422
    assert c.get("/v1/memories?q=original").json() == []
    pid = c.post("/v1/projects",json={"name":"Shared","confirm":True}).json()["id"]
    membership = f"/v1/projects/{pid}/members/{member['id']}"
    c.put(membership,json={"enabled":True,"confirm":True}).raise_for_status()
    params = {"scope":"project","project_id":pid}
    c.post("/v1/memories/import",params=params,json=archive,headers=auth).raise_for_status()
    note = c.get("/v1/memories",params=params,headers=auth).json()[0]
    c.put(membership,json={"enabled":False,"confirm":True}).raise_for_status()
    assert c.get("/v1/memories/export",params=params,headers=auth).status_code == 404
    assert c.put(f"/v1/memories/{note['id']}",json=initial,headers=auth).status_code == 404
