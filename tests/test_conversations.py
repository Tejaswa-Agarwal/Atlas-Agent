import sqlite3
from fastapi.testclient import TestClient

from app.main import create_app


def test_named_conversation_lifecycle(team):
    client, path = team
    member = client.post("/v1/users", json={"name":"Member","confirm":True}).json()
    other = {"Authorization":"Bearer " + member["token"]}
    cid = client.post("/v1/conversations", json={"name":"Review"}).json()["id"]
    url = "/v1/conversations/" + cid
    prompt = {"prompt":"draft", "conversation_id":cid}
    assert client.post("/v1/session", json=prompt).status_code == 200
    assert client.get("/v1/session").json() == []
    assert client.get(url, headers=other).status_code == 404
    assert client.get("/v1/conversations", headers=other).json() == []
    assert "last_turn" not in client.get("/v1/conversations").json()[0]
    assert client.get("/v1/conversations?activity=true").json()[0]["last_turn"] > 0
    assert client.get("/v1/conversations?activity=true", headers=other).json() == []
    assert client.post("/v1/session", headers=other, json=prompt).status_code == 404
    assert client.get("/v1/conversations?q=unrelated").json() == []
    assert client.get("/v1/conversations?q=VIEW").json()[0]["id"] == cid
    update = {"name":"Finished", "archived":True, "confirm":True}
    assert client.put(url, json=update).status_code == 200
    assert client.post("/v1/session", json=prompt).status_code == 409
    assert client.get("/v1/conversations").json() == []
    with TestClient(create_app(client.app.state.settings), headers=client.headers) as restarted:
        assert restarted.get("/v1/conversations?archived=true").json()[0]["name"] == "Finished"
        assert restarted.get("/v1/session",params={"conversation_id":cid}).json()[0]["prompt"] == "draft"
        assert restarted.put(url,json={**update,"archived":False}).status_code == 200
        assert restarted.request("DELETE",url,json={"confirm":True}).is_success
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM session_turns WHERE conversation_id=?", (cid,)).fetchone()[0] == 0


def test_project_conversation_checks_membership_and_creator(team):
    c,_ = team
    pid = c.post("/v1/projects",json={"name":"Design","confirm":True}).json()["id"]
    member = c.post("/v1/users",json={"name":"Reviewer","confirm":True}).json()
    auth = {"Authorization":"Bearer " + member["token"]}
    access = f"/v1/projects/{pid}/members/{member['id']}"
    cid = c.post("/v1/conversations",json={"name":"Review","project_id":pid}).json()["id"]
    params = {"project_id":pid,"conversation_id":cid}
    assert c.get("/v1/session",params=params,headers=auth).status_code == 404
    c.put(access,json={"enabled":True,"confirm":True}).raise_for_status()
    assert c.post("/v1/session",json={**params,"prompt":"shared"},headers=auth).is_success
    assert c.get("/v1/session",params=params).json()[0]["prompt"] == "shared"
    assert c.request("DELETE","/v1/conversations/"+cid,json={"confirm":True},headers=auth).status_code == 404
    c.put(access,json={"enabled":False,"confirm":True}).raise_for_status()
    assert c.get("/v1/session",params=params,headers=auth).status_code == 404


def test_history_cursor_stays_in_conversation(team):
    c, path = team
    first, second = [c.post("/v1/conversations", json={"name":name}).json()["id"]
                     for name in ("First", "Second")]
    with sqlite3.connect(path) as db:
        db.executemany("""INSERT INTO session_turns(author,prompt,reply,conversation_id)
                          VALUES('owner',?,'ok',?)""",
                       [(str(i), cid) for i in range(17) for cid in (first, second)])
    page = c.get("/v1/session", params={"conversation_id":first}).json()
    assert [x["prompt"] for x in page] == list(map(str, range(2,17)))
    earlier = c.get("/v1/session", params={"conversation_id":first,"before":page[0]["id"]}).json()
    assert [x["prompt"] for x in earlier] == ["0","1"]


def test_archiving_during_inference_blocks_transcript_and_reply(team):
    import asyncio
    from types import SimpleNamespace
    from fastapi import HTTPException
    import pytest

    c, path = team
    cid = c.post("/v1/conversations", json={"name":"In flight"}).json()["id"]

    async def generate(messages, tools):
        with sqlite3.connect(path) as db:
            db.execute("UPDATE conversations SET archived=1 WHERE id=?", (cid,))
        return SimpleNamespace(reply="private result")

    async def run():
        from app.core.team import Team, User
        from app.database.store import open_database
        async with open_database(path) as db:
            with pytest.raises(HTTPException) as denied:
                await Team(db,path).converse(User("owner","owner"), None, "hello", False, generate, cid)
            assert denied.value.status_code == 403
    asyncio.run(run())
    assert c.get("/v1/session",params={"conversation_id":cid}).json() == []
