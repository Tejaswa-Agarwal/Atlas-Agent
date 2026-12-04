import asyncio
import json
import sqlite3
import time

import httpx

from test_chat_runs import chunk, provider, wait


def account(c, role):
    user = c.post("/v1/users", json={"name": role, "role": role, "confirm": True}).raise_for_status().json()
    return user["id"], {"Authorization": "Bearer " + user["token"]}


def create(c, **fields):
    return c.post("/v1/agents/manage", json={
        "name": "Scout", "purpose": "Analyze releases", "soul_md": "Scout persona", "confirm": True, **fields,
    }).raise_for_status().json()["id"]


def publish(c, aid, mode, enabled=True):
    return c.put(f"/v1/agents/manage/{aid}/publication",
                 json={"visibility": mode, "published": enabled, "confirm": True}).raise_for_status()


def thread(c, aid, headers=None):
    return c.post("/v1/conversations", headers=headers, json={"name": "Trial", "agent_id": aid})


def directory(c, headers=None):
    return c.get("/v1/agents", headers=headers).raise_for_status().json()


def test_only_owner_manages_agents_and_visibility_is_enforced(team):
    c, _ = team
    uid, member = account(c, "member")
    _, admin = account(c, "admin")
    _, viewer = account(c, "viewer")
    guest = {"Authorization": "Bearer unknown"}
    aid = create(c)
    base = f"/v1/agents/manage/{aid}"
    assert c.get("/v1/agents", headers=guest).status_code == 401
    for auth in (member, admin, viewer):
        assert c.get("/v1/agents/manage", headers=auth).status_code == 403
        assert c.post("/v1/agents/manage", headers=auth, json={"name":"Denied","confirm":True}).status_code == 403
        assert c.put(base, headers=auth, json={"name":"Denied","confirm":True}).status_code == 403
        assert c.put(base + "/publication", headers=auth,
                     json={"visibility":"public","published":True,"confirm":True}).status_code == 403
        assert c.put(base + "/state", headers=auth, json={"action": "pause", "confirm": True}).status_code == 403
        assert thread(c, aid, auth).status_code in (403,404)
        assert {entry["id"] for entry in directory(c, auth)["agents"]} == {"atlas"}
    assert thread(c, aid).status_code == 201
    publish(c, aid, "private")
    assert thread(c, aid, member).status_code == 404
    publish(c, aid, "restricted")
    assert thread(c, aid, member).status_code == 404
    grant = base + "/access/" + uid
    c.put(grant, json={"enabled":True,"confirm":True}).raise_for_status()
    created = thread(c, aid, member).raise_for_status().json()["id"]
    assert c.get(f"/v1/conversations/{created}", headers=member).status_code == 200
    c.put(grant, json={"enabled":False,"confirm":True}).raise_for_status()
    assert c.get(f"/v1/conversations/{created}", headers=member).status_code == 404
    assert c.get("/v1/conversations", headers=member).json() == []
    publish(c, aid, "public")
    assert thread(c, aid, admin).status_code == 201
    assert not thread(c, aid, viewer).is_success
    c.put(base + "/default", json={"confirm":True}).raise_for_status()
    assert directory(c, member)["default"] == aid
    projection, = [item for item in directory(c, member)["agents"] if item["id"] == aid]
    assert "soul_md" not in projection and "routes" not in projection and projection["mode"] == "on-demand"
    publish(c, aid, "public", False)
    assert directory(c, member)["default"] == "atlas"
    assert c.get(f"/v1/conversations/{created}", headers=member).status_code == 404
    duplicate = c.post(base + "/duplicate", json={"confirm":True}).raise_for_status().json()["id"]
    results = c.get("/v1/agents/manage").raise_for_status().json()["agents"]
    copied, = [item for item in results if item["id"] == duplicate]
    assert copied["visibility"] == "private" and not copied["published"] and not copied["users"]
    assert copied["soul_md"] == "Scout persona"
    c.put(base + "/state", json={"action":"archive","confirm":True}).raise_for_status()
    assert thread(c, aid).status_code == 409
    c.put(base + "/state", json={"action":"restore","confirm":True}).raise_for_status()
    assert thread(c, aid).status_code == 201
    c.request("DELETE", base, json={"confirm":True}).raise_for_status()
    assert len(c.get("/v1/agents/manage").json()["agents"]) == 1


def test_runs_use_owner_routes_and_isolated_context_with_a_quota(team):
    c, _ = team
    _, one = account(c, "member")
    _, two = account(c, "member")
    sent = []

    def upstream(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, content=chunk("Scout consulted.", "stop"))

    c.app.state.router.providers = [
        asyncio.run(provider("first", lambda _: httpx.Response(429))),
        asyncio.run(provider("second", upstream)),
    ]
    aid = create(c, routes=[["first","free"],["second","free"]], max_tokens=20, daily_tokens=40,
                 grants=["clock.read"], knowledge_md="Only Scout shared facts.")
    other = create(c, name="Tern", routes=[["second","free"]], soul_md="Only Tern's settings.")
    publish(c, aid, "public")
    publish(c, other, "public")
    cid = thread(c, aid, one).raise_for_status().json()["id"]
    cid_other = thread(c, other, one).raise_for_status().json()["id"]
    cid_two = thread(c, aid, two).raise_for_status().json()["id"]
    note = c.post("/v1/memories", headers=one, json={"content":"Scout legacy note"}).raise_for_status()
    assert note.is_success
    assert c.put(f"/v1/conversations/{cid}/routes", headers=one, json={"provider":"second","model":"free"}).status_code == 403
    assert c.post("/v1/session", headers=one, json={"conversation_id":cid,"prompt":"Unsafe bypass"}).status_code == 409

    def run(cid, auth, text, status="completed"):
        rid = c.post("/v1/runs", headers=auth, json={"conversation_id":cid,"prompt":text,"use_tools":True}).raise_for_status().json()["id"]
        return rid, wait_for(c, rid, auth, status)

    rid, _ = run(cid, one, "Scout proprietary notes")
    payload = sent[-1]
    assert payload["max_tokens"] == 20
    assert {tool["function"]["name"] for tool in payload["tools"]} == {"utc_now"}
    assert "Scout persona" in payload["messages"][0]["content"]
    assert not any("Scout legacy note" in message["content"] for message in payload["messages"])
    assert c.get(f"/v1/runs/{rid}", headers=two).status_code == 404
    assert c.get("/v1/session", headers=two, params={"conversation_id":cid_two}).json() == []
    run(cid_other, one, "Say hello")
    assert "Only Tern's settings." in sent[-1]["messages"][0]["content"]
    assert not any("proprietary notes" in message["content"] for message in sent[-1]["messages"])
    _, blocked = run(cid_two, two, "Try Scout again", "failed")
    assert any("daily output-token budget" in event["value"] for event in blocked["events"])
    managed = c.get("/v1/agents/manage").json()["agents"]
    scout, = [item for item in managed if item["id"] == aid]
    assert scout["completed"] == 1 and scout["reserved_today"] == 40 and scout["attempts_today"] == 2


def wait_for(c, rid, headers, status):
    for _ in range(150):
        result = c.get("/v1/runs/" + rid, headers=headers).raise_for_status().json()
        if result["status"] == status:
            return result
        time.sleep(.02)
    raise AssertionError(result)


def test_agent_files_memory_and_emergency_stop(team):
    c, _ = team
    uid, alice = account(c, "member")
    _, bob = account(c, "admin")
    payloads = []

    def response(request):
        payloads.append(json.loads(request.content))
        return httpx.Response(200, content=chunk("finished", "stop"))

    c.app.state.router.providers = [asyncio.run(provider("first", response))]
    north = create(c, name="North", memory_enabled=True, grants=["files.read"])
    south = create(c, name="South", memory_enabled=True)
    publish(c, north, "public")
    publish(c, south, "public")
    first = thread(c, north, alice).raise_for_status().json()["id"]
    sibling = thread(c, north, alice).raise_for_status().json()["id"]
    different = thread(c, south, alice).raise_for_status().json()["id"]
    foreign = thread(c, north, bob).raise_for_status().json()["id"]
    files = f"/v1/conversations/{first}/files"
    fid = c.post(files, headers=alice, params={"name": "sample.txt"}, content=b"private file").raise_for_status().json()["id"]
    assert c.get(files + "/" + fid, headers=bob).status_code == 404
    assert c.post("/v1/runs", headers=alice,
                  json={"conversation_id": different, "file_id": fid, "prompt": "Try reading"}).status_code == 404

    from app.core.team import User
    from app.tools.document_sections import Conversation, bind_documents
    from fastapi import HTTPException
    import pytest

    # Tools enforce both scopes on top of the attachment and conversation APIs.

    async def list_file(source, target):
        binding = bind_documents(c.app.state, User(uid, "member"), None, source, None)
        return await binding["list_chat_attachments"].handler(Conversation(conversation_id=target))

    assert "sample.txt" in c.portal.call(list_file, sibling, first)
    for source, target in ((different, first), (first, foreign)):
        with pytest.raises(HTTPException, match="404"):
            c.portal.call(list_file, source, target)

    def say(cid, auth, prompt):
        rid = c.post("/v1/runs", headers=auth, json={"conversation_id":cid,"prompt":prompt}).raise_for_status().json()["id"]
        wait_for(c, rid, auth, "completed")
        return payloads[-1]["messages"]

    saved = "Blueprints live under Redwood"
    say(first, alice, "Remember: " + saved)
    assert any(saved in m["content"] for m in say(sibling, alice, "Where are the blueprints?"))
    assert not any(saved in m["content"] for m in say(different, alice, "Where are the blueprints?"))
    assert not any(saved in m["content"] for m in say(foreign, bob, "Where are the blueprints?"))
    notes = f"/v1/agents/{north}/memories"
    entry, = c.get(notes, headers=alice).json()
    assert c.get(notes, headers=bob).json() == []
    assert c.request("DELETE", f"{notes}/{entry['id']}", headers=bob, json={"confirm":True}).status_code == 404
    c.request("DELETE", f"{notes}/{entry['id']}", headers=alice, json={"confirm":True}).raise_for_status()
    assert c.get(notes, headers=alice).json() == []

    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield chunk("working")
            await asyncio.sleep(60)

    c.app.state.router.providers = [asyncio.run(provider("slow", lambda _: httpx.Response(200, stream=Slow())))]
    rid = c.post("/v1/runs", headers=alice, json={"conversation_id":first,"prompt":"Wait here"}).raise_for_status().json()["id"]
    url = "/v1/runs/" + rid
    wait(c, url, lambda _: len(c.get(url, headers=alice).json()["events"]) >= 2)
    c.put(f"/v1/agents/manage/{north}/state", json={"action":"stop","confirm":True}).raise_for_status()
    assert c.get(url, headers=alice).json()["status"] == "cancelled"
    assert c.post("/v1/runs", headers=alice, json={"conversation_id":first,"prompt":"Try again"}).status_code == 409


def test_scheduled_runs_are_owner_only_and_do_not_recall_user_context(team):
    c, path = team
    _, admin = account(c, "admin")
    sent = []

    def response(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices":[{"message":{"content":"Scheduled result"}}]})

    c.app.state.router.providers = [asyncio.run(provider("first", response))]
    aid = create(c, experimental=True, memory_enabled=True, knowledge_md="Schedule belongs to the owner")
    base = f"/v1/agents/manage/{aid}"
    assert c.put(base + "/publication", json={"visibility":"public","published":True,"confirm":True}).status_code == 422
    c.post("/v1/memories", json={"content":"Hidden private memory"}).raise_for_status()
    settings = {"enabled":True,"interval_seconds":60,"prompt":"Review the roadmap","confirm":True}
    assert c.put(base + "/schedule", headers=admin, json=settings).status_code == 403
    c.put(base + "/schedule", json=settings).raise_for_status()
    with sqlite3.connect(path) as db:
        db.execute("UPDATE job_schedules SET next_run=? WHERE agent_id=?", (int(time.time())-1, aid))
    for _ in range(160):
        jobs = c.get("/v1/jobs").json()
        if jobs and jobs[0]["status"] == "succeeded":
            break
        time.sleep(.025)
    assert jobs[0]["status"] == "succeeded"
    url = "/v1/jobs/" + jobs[0]["id"]
    assert c.get(url).json()["result"]["reply"] == "Scheduled result"
    assert c.get(url, headers=admin).status_code == 404
    assert "Schedule belongs to the owner" in sent[0]["messages"][0]["content"]
    assert "Hidden private memory" not in str(sent[0]) and not sent[0].get("tools")
    c.put(base + "/state", json={"action":"archive","confirm":True}).raise_for_status()
    assert not c.get("/v1/agents/manage").json()["agents"][0]["schedule"]["enabled"]
    c.request("DELETE", base, json={"confirm":True}).raise_for_status()
    assert c.get(url).json()["status"] == "succeeded"


def test_publication_conversation_and_agent_memory_survive_restart(tmp_path):
    from fastapi.testclient import TestClient
    from pydantic import SecretStr

    from app.config import ProviderConfig, Settings
    from app.main import create_app

    token = SecretStr("test-owner-" + "x" * 32)
    config = Settings(token, tmp_path / "restart.sqlite3",
                      (ProviderConfig("fake", "https://model.test", "free", SecretStr("fixture")),))
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=chunk("Saved", "stop")))

    def client():
        return TestClient(create_app(config, transport),
                          headers={"Authorization": "Bearer " + token.get_secret_value()})

    with client() as c:
        aid = create(c, memory_enabled=True, identity_md="Durable identity")
        _, auth = account(c, "member")
        publish(c, aid, "public")
        c.put(f"/v1/agents/manage/{aid}/default", json={"confirm":True}).raise_for_status()
        cid = thread(c, aid, auth).raise_for_status().json()["id"]
        rid = c.post("/v1/runs", headers=auth, json={"conversation_id":cid,
                     "prompt":"Remember: staging uses a red label"}).raise_for_status().json()["id"]
        wait_for(c, rid, auth, "completed")
    with client() as c:
        assert directory(c, auth)["default"] == aid
        assert c.get(f"/v1/conversations/{cid}", headers=auth).json()["agent"]["id"] == aid
        assert c.get("/v1/session", headers=auth, params={"conversation_id":cid}).json()[0]["reply"] == "Saved"
        assert c.get(f"/v1/agents/{aid}/memories", headers=auth).json()[0]["content"] == "staging uses a red label"
        assert c.get(f"/v1/agents/{aid}/memories").json() == []
