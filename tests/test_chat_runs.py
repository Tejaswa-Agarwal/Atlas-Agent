import asyncio
import json
import sqlite3
import time

import httpx

from app.config import DEFAULTS, ProviderConfig
from app.providers.compatible import CompatibleProvider
from pydantic import SecretStr


async def provider(name, transport, *, base="https://test.invalid"):
    client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
    return CompatibleProvider(ProviderConfig(name,base,"free",SecretStr("test")),client)


def chunk(text, finish=None):
    return ("data: "+json.dumps({"choices":[{"delta":{"content":text},"finish_reason":finish}]})+"\n\n").encode()


def wait(client, url, predicate, *, headers=None):
    for _ in range(150):
        state = client.get(url, headers=headers).json()
        if predicate(state):
            return state
        time.sleep(.02)
    raise AssertionError(state)


def test_interrupted_stream_fallback_replay_and_files(team):
    c, path = team
    payloads = []
    def transport(request):
        body = json.loads(request.content)
        assert body["stream"] is True
        payloads.append(body)
        return httpx.Response(200,content=chunk("partial") if len(payloads)==1 else chunk("final","stop")+b"data: [DONE]\n\n")
    c.app.state.router.providers = [asyncio.run(provider(n,transport)) for n in ("first","second")]
    cid = c.post("/v1/conversations",json={"name":"Notes"}).json()["id"]
    member = c.post("/v1/users",json={"name":"Member","confirm":True}).json()
    auth = {"Authorization":"Bearer "+member["token"]}
    files = "/v1/conversations/"+cid+"/files"
    fid = c.post(files,params={"name":"hello.txt"},content=b"attachment text").json()["id"]
    assert c.get(files+"/"+fid).content == b"attachment text"
    assert c.get(files+"/"+fid,headers=auth).status_code==404
    assert c.post(files,headers=auth,params={"name":"bad.txt"},content=b"x").status_code==404
    args = {"prompt":"inspect","conversation_id":cid,"file_id":fid}
    url = "/v1/runs/"+c.post("/v1/runs",json=args).json()["id"]
    state = wait(c,url,lambda x:x["status"]=="completed")
    assert [e["kind"] for e in state["events"]]==["attempt","text","attempt_failed","attempt","text"]
    cursor = state["events"][1]["id"]
    assert c.get(url,params={"after":cursor}).json()["events"]==state["events"][2:]
    assert c.get(url,headers=auth).status_code==404
    assert c.post("/v1/runs",json=args,headers=auth).status_code==404
    assert "attachment text" in payloads[-1]["messages"][-1]["content"]
    history = c.get("/v1/session",params={"conversation_id":cid}).json()
    assert [t["reply"] for t in history]==["final"]
    assert c.get("/v1/conversations?q=inspect").json()[0]["id"]==cid
    url = "/v1/runs/"+c.post("/v1/runs",json={**args,"prompt":"Who are you?","source_turn":history[0]["id"]}).json()["id"]
    wait(c,url,lambda x:x["status"]=="completed")
    assert [message["role"] for message in payloads[-1]["messages"]] == ["system", "user"]
    assert payloads[-1]["messages"][-1]["content"].startswith("Who are you?\n\nAttached file ")
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM session_turns").fetchone()==(2,)


def test_shared_run_cancel_revocation_and_restart(team):
    c, path = team
    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield chunk("working")
            await asyncio.sleep(60)
    c.app.state.router.providers=[asyncio.run(provider("slow",lambda r:httpx.Response(200,stream=Slow())))]
    pid = c.post("/v1/projects",json={"name":"Design","confirm":True}).json()["id"]
    member = c.post("/v1/users",json={"name":"Member","confirm":True}).json()
    auth = {"Authorization":"Bearer "+member["token"]}
    access = f"/v1/projects/{pid}/members/{member['id']}"
    c.put(access,json={"enabled":True,"confirm":True}).raise_for_status()
    url = "/v1/runs/"+c.post("/v1/runs",json={"prompt":"slow","project_id":pid}).json()["id"]
    wait(c,url,lambda x:len(x["events"])>=2)
    assert c.get(url,headers=auth).json()["events"][-1]["value"]=="working"
    assert c.delete(url,headers=auth).status_code==403
    c.put(access,json={"enabled":False,"confirm":True}).raise_for_status()
    assert c.get(url,headers=auth).status_code==404
    assert c.delete(url).is_success
    assert c.get(url).json()["status"]=="cancelled"
    assert c.get("/v1/session",params={"project_id":pid}).json()==[]
    with sqlite3.connect(path) as db:
        db.execute("UPDATE chat_runs SET status='running'")
    from fastapi.testclient import TestClient
    from app.main import create_app
    with TestClient(create_app(c.app.state.settings),headers=c.headers) as restarted:
        recovered = restarted.get(url).json()
        assert recovered["status"]=="interrupted"
        assert recovered["events"][-1]["value"]=="working"


def test_streamed_tools_approvals_and_route_policy(team):
    c, _ = team
    sent = []
    def transport(request):
        body = json.loads(request.content)
        sent.append(body)
        assert body["model"]=="sample/free:free"
        if body["messages"][-1]["role"]=="tool":
            return httpx.Response(200,content=chunk("proposed","stop"))
        call = {"index":0,"id":"abc","function":{"name":"file_write","arguments":json.dumps({"name":"notes.txt","content":"review"})}}
        frame = {"choices":[{"delta":{"tool_calls":[call]},"finish_reason":"tool_calls"}]}
        return httpx.Response(200,content="data: "+json.dumps(frame)+"\n\ndata: [DONE]\n\n")
    c.app.state.router.providers=[asyncio.run(provider("openrouter",transport,base=DEFAULTS["openrouter"][0]))]
    cid = c.post("/v1/conversations",json={"name":"Files"}).json()["id"]
    path = f"/v1/conversations/{cid}/routes"
    assert c.put(path,json={"provider":"openrouter","model":"paid"}).status_code==422
    c.put(path,json={"provider":"openrouter","model":"sample/free:free"}).raise_for_status()
    assert c.get(path).json()["preferred"]==["openrouter","sample/free:free"]
    run = c.post("/v1/runs",json={"conversation_id":cid,"prompt":"draft","use_tools":True}).json()["id"]
    url = "/v1/runs/"+run
    state = wait(c,url,lambda x:x["status"]=="completed")
    assert len(sent)==2 and sent[0]["tools"]
    assert [e["kind"] for e in state["events"]]==["attempt","tool","approval","tool","attempt","text"]
    proposal = c.get("/v1/write-proposals").json()[0]["id"]
    c.post(f"/v1/write-proposals/{proposal}/decision",json={"approve":False,"confirm":True}).raise_for_status()
    assert c.get(url).json()["events"][-1]["value"]=="declined"


def test_project_image_attachment_limits_and_membership(team, monkeypatch):
    from app.core import image_preview

    monkeypatch.setattr(image_preview, "available", lambda: False)
    c,_ = team
    payloads=[]
    def transport(request):
        payloads.append(json.loads(request.content))
        return httpx.Response(200,content=chunk("ok","stop"))
    c.app.state.router.providers=[asyncio.run(provider("image",transport))]
    pid=c.post("/v1/projects",json={"name":"Images","confirm":True}).json()["id"]
    cid=c.post("/v1/conversations",json={"name":"Figures","project_id":pid}).json()["id"]
    path=f"/v1/conversations/{cid}/files"
    params={"project_id":pid,"name":"figure.png"}
    assert c.post(path,params=params,content=b"<svg/>").status_code==422
    assert c.post(path,params=params,headers={"content-length": "50000001"}).status_code==413
    import base64
    png=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6jS8AAAAASUVORK5CYII=")
    fid=c.post(path,params=params,content=png).json()["id"]
    large_image = png + b"x" * (1024 * 1024)
    saved = c.post(path, params=params, content=large_image).raise_for_status().json()
    assert c.get(path + "/" + saved["id"], params={"project_id": pid}).content == large_image
    denied = c.post("/v1/runs", json={
        "project_id": pid, "conversation_id": cid, "file_id": saved["id"], "prompt": "describe",
    })
    assert denied.status_code == 422 and "1 MiB" in denied.json()["detail"]
    user=c.post("/v1/users",json={"name":"Guest","confirm":True}).json()
    auth={"Authorization":"Bearer "+user["token"]}
    member=f"/v1/projects/{pid}/members/{user['id']}"
    for enabled,expected in ((False,404),(True,200),(False,404)):
        c.put(member,json={"enabled":enabled,"confirm":True}).raise_for_status()
        assert c.get(path+"/"+fid,params=params,headers=auth).status_code==expected
    rid=c.post("/v1/runs",json={"project_id":pid,"conversation_id":cid,"file_id":fid,"prompt":"describe"}).json()["id"]
    wait(c,"/v1/runs/"+rid,lambda x:x["status"]=="completed")
    assert payloads[0]["messages"][-1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_schema_eight_preserves_existing_installation(tmp_path):
    from app.database.store import open_database, MIGRATIONS
    path=tmp_path/"old.sqlite3"
    with sqlite3.connect(path) as db:
        for file in sorted(MIGRATIONS.glob("*.sql"))[:8]:
            db.executescript(file.read_text())
        db.execute("INSERT INTO users(id,name,role,token_hash) VALUES('reader','Reader','member','old digest')")
        db.execute("INSERT INTO projects VALUES('p','Project',NULL,'owner')")
        db.execute("INSERT INTO project_members VALUES('p','reader')")
        db.execute("INSERT INTO conversations VALUES('c','reader','p','Legacy',0)")
        db.execute("INSERT INTO session_turns(author,project_id,conversation_id,prompt,reply) VALUES('reader','p','c','old','reply')")
        db.execute("INSERT INTO memories(owner_id,scope,project_id,kind,content) VALUES('reader','project','p','fact','note')")
        db.execute("INSERT INTO managed_providers VALUES('nvidia','base','model',?,1)",(b'opaque ciphertext',))
        db.execute("PRAGMA user_version=8")
        tables=("users","projects","project_members","session_turns","memories","managed_providers")
        def snapshot(connection):
            original = {"users":"id,name,role,token_hash,discord_id"}
            return {t:connection.execute(f"SELECT {original.get(t,'*')} FROM {t}").fetchall() for t in tables}
        before=snapshot(db)
    async def upgrade():
        async with open_database(path):
            pass
    asyncio.run(upgrade())
    with sqlite3.connect(path) as db:
        assert before==snapshot(db)
        assert db.execute("SELECT count(*) FROM users WHERE suspended_at IS NOT NULL").fetchone()==(0,)
        assert db.execute("SELECT * FROM conversations").fetchone()==("c","reader","p","Legacy",0,None,None,None)
        assert db.execute("PRAGMA foreign_key_check").fetchall()==[]


def test_sse_reconnect_cursor_and_private_isolation(team):
    c,_=team
    c.app.state.router.providers=[asyncio.run(provider("fake",lambda r:httpx.Response(200,content=chunk("hello","stop"))))]
    rid=c.post("/v1/runs",json={"prompt":"test"}).json()["id"]
    url="/v1/runs/"+rid
    page=wait(c,url,lambda x:x["status"]=="completed")
    cursor=page["events"][0]["id"]
    stream=c.get(url+"/stream",headers={"Last-Event-ID":str(cursor)})
    assert stream.headers["content-type"].startswith("text/event-stream")
    assert "event: terminal\ndata: \"completed\"" in stream.text
    assert len([s for s in stream.text.splitlines() if s.startswith("id:")])==1
    assert '"value": "hello"' in stream.text
    user=c.post("/v1/users",json={"name":"Outsider","confirm":True}).json()
    assert c.get(url+"/stream",headers={"Authorization":"Bearer "+user["token"]}).status_code==404


def test_job_events_scoped_and_ordered(team):
    c,_=team
    import time
    user=c.post("/v1/users",json={"name":"Other","confirm":True}).json()
    auth={"Authorization":"Bearer "+user["token"]}
    jid=c.post("/v1/jobs",json={"prompt":"queued","run_at":int(time.time())+3600}).json()["id"]
    initial=c.get("/v1/job-events").json()
    assert initial[-1]["job"]==jid
    c.post(f"/v1/jobs/{jid}/cancel").raise_for_status()
    later=c.get("/v1/job-events",params={"after":initial[-1]["id"]}).json()
    assert later[-1]["description"].startswith("cancelled")
    assert c.get("/v1/job-events",headers=auth).json()==[]


def test_image_routing_skips_text_model_and_keeps_pinned_route(team):
    import base64

    from app.config import DEFAULTS, GROQ_ROUTE

    client, _ = team
    attempts = []
    reject_image_route = False

    def transport(request):
        body = json.loads(request.content)
        name = request.url.host
        attempts.append((name, body["messages"][-1]["content"]))
        if name == "openrouter.test" and reject_image_route:
            return httpx.Response(503)
        return httpx.Response(200, content=chunk("ok", "stop"))

    async def load_routes():
        return [
            await provider("unknown", transport),
            CompatibleProvider(ProviderConfig("groq", "https://groq.test", GROQ_ROUTE[1], SecretStr("test")),
                               httpx.AsyncClient(transport=httpx.MockTransport(transport))),
            CompatibleProvider(ProviderConfig("openrouter", "https://openrouter.test", DEFAULTS["openrouter"][1], SecretStr("test")),
                               httpx.AsyncClient(transport=httpx.MockTransport(transport))),
        ]

    unknown, text, vision = asyncio.run(load_routes())
    router = client.app.state.router
    router.retries = 0
    router.providers = [unknown, text, vision]
    thread = client.post("/v1/conversations", json={"name": "Image routing"}).raise_for_status().json()["id"]
    path = f"/v1/conversations/{thread}"
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6jS8AAAAASUVORK5CYII=")
    file_id = client.post(path + "/files", params={"name": "image.PNG"}, content=png).raise_for_status().json()["id"]
    image = {"prompt": "Describe", "conversation_id": thread, "file_id": file_id}
    assert "image_support" not in client.get(path + "/routes").json()
    assert client.get(path + "/routes?include_capabilities=true").json()["image_support"] == [
        ["unknown", "free", None], ["groq", GROQ_ROUTE[1], False], ["openrouter", DEFAULTS["openrouter"][1], True],
    ]
    client.put(path + "/routes", json={"provider": "groq", "model": GROQ_ROUTE[1]}).raise_for_status()
    response = client.post("/v1/runs", json=image)
    assert response.status_code == 422
    assert "selected model cannot accept images" in response.json()["detail"]
    assert not attempts
    assert client.get("/v1/runs", params={"conversation_id": thread}).json() == []

    response = client.post("/v1/runs", json={"prompt": "Text only", "conversation_id": thread}).raise_for_status()
    wait(client, "/v1/runs/" + response.json()["id"], lambda run: run["status"] == "completed")
    assert attempts.pop() == ("groq.test", "Text only")

    client.put(path + "/routes", json={}).raise_for_status()
    response = client.post("/v1/runs", json=image).raise_for_status()
    wait(client, "/v1/runs/" + response.json()["id"], lambda run: run["status"] == "completed")
    assert [name for name, _ in attempts] == ["openrouter.test"]
    assert attempts.pop()[1][1]["image_url"]["url"].startswith("data:image/png;base64,")

    reject_image_route = True
    response = client.post("/v1/runs", json=image).raise_for_status()
    wait(client, "/v1/runs/" + response.json()["id"], lambda run: run["status"] == "completed")
    assert [name for name, _ in attempts] == ["openrouter.test", "test.invalid"]
    attempts.clear()
    client.put(path + "/routes", json={"provider": "unknown", "model": "free"}).raise_for_status()
    response = client.post("/v1/runs", json=image).raise_for_status()
    wait(client, "/v1/runs/" + response.json()["id"], lambda run: run["status"] == "completed")
    assert [name for name, _ in attempts] == ["test.invalid"]
    router.providers = [text]
    response = client.post("/v1/runs", json=image)
    assert response.status_code == 422
    assert "selected route is unavailable" in response.json()["detail"]
    client.put(path + "/routes", json={}).raise_for_status()
    response = client.post("/v1/runs", json=image)
    assert response.status_code == 422
    assert "No enabled route" in response.json()["detail"]


def test_generated_download_is_scoped_and_committed_with_reply(team):
    from io import BytesIO
    from xml.etree import ElementTree
    from zipfile import ZipFile

    c, path = team

    class SlowReply(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield chunk("Working")
            await asyncio.sleep(60)

    def transport(request):
        body = json.loads(request.content)
        if body["messages"][-1]["role"] == "tool":
            assert "Staged report.docx" in body["messages"][-1]["content"]
            if any(message["content"] == "Cancel report" for message in body["messages"] if message["role"] == "user"):
                return httpx.Response(200, stream=SlowReply())
            return httpx.Response(200, content=chunk("The report is ready.", "stop"))
        assert "create_chat_file" in [tool["function"]["name"] for tool in body["tools"]]
        call = {"index": 0, "id": "artifact", "function": {
            "name": "create_chat_file", "arguments": json.dumps({"name": "report.docx", "content": "Research & results"}),
        }}
        frame = {"choices": [{"delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]}
        return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")

    c.app.state.router.providers = [asyncio.run(provider("files", transport))]
    project = c.post("/v1/projects", json={"name": "Research", "confirm": True}).raise_for_status().json()["id"]
    cid = c.post("/v1/conversations", json={"name": "Reports", "project_id": project}).raise_for_status().json()["id"]
    args = {"project_id": project, "conversation_id": cid}
    fid = c.post(f"/v1/conversations/{cid}/files", params={"project_id": project, "name": "source.csv"},
                 content=b"metric,value\npeople,3").raise_for_status().json()["id"]
    rid = c.post("/v1/runs", json={**args, "prompt": "Make a report", "file_id": fid, "use_tools": True}).raise_for_status().json()["id"]
    wait(c, f"/v1/runs/{rid}", lambda result: result["status"] == "completed")
    turn, = c.get("/v1/session", params={**args, "include_ids": True}).raise_for_status().json()
    item, = turn["artifacts"]
    assert item["name"] == "report.docx" and turn["reply"] == "The report is ready."
    download = f"/v1/runs/{rid}/artifacts/{item['id']}"
    response = c.get(download).raise_for_status()
    assert item["size"] == len(response.content)
    assert "report.docx" in response.headers["content-disposition"]
    with ZipFile(BytesIO(response.content)) as docx:
        root = ElementTree.fromstring(docx.read("word/document.xml"))
        assert root.find(".//{*}t").text == "Research & results"

    pending = c.post("/v1/runs", json={**args, "prompt": "Cancel report", "use_tools": True}).raise_for_status().json()["id"]
    pending_path = f"/v1/runs/{pending}"
    wait(c, pending_path, lambda result: any(event["kind"] == "text" for event in result["events"]))
    c.delete(pending_path).raise_for_status()
    assert c.get(pending_path).json()["status"] == "cancelled"
    assert c.get("/v1/session", params={**args, "include_ids": True}).json() == [turn]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM chat_artifacts WHERE run_id=?", (pending,)).fetchone() == (0,)

    member = c.post("/v1/users", json={"name": "Member", "confirm": True}).json()
    auth = {"Authorization": "Bearer " + member["token"]}
    access = f"/v1/projects/{project}/members/{member['id']}"
    for enabled, expected in ((False, 404), (True, 200), (False, 404)):
        c.put(access, json={"enabled": enabled, "confirm": True}).raise_for_status()
        assert c.get(download, headers=auth).status_code == expected
        saved = c.post(download+"/save",headers=auth,json={"confirm":True})
        assert saved.status_code == expected
        if enabled:
            library = "/v1/library/"+saved.json()["id"]
            assert c.get(library,headers=auth).content == response.content
            assert c.post(download+"/save",json={"confirm":True}).json()==saved.json()
    assert c.get(library,headers=auth).status_code==404
    assert c.request("DELETE",library,headers=auth,json={"confirm":True}).status_code==404
    assert c.get("/v1/library").json()==[]
    revision = c.post(download+"/revise",json={"confirm":True}).raise_for_status().json()
    assert c.post(download+"/revise",json={"confirm":True}).json()==revision
    assert c.post(download+"/revise",headers=auth,json={"confirm":True}).status_code==404
    revised = c.post("/v1/runs",json={**args,"file_id":revision["id"],"prompt":"Revise report","use_tools":True}).raise_for_status().json()
    wait(c, "/v1/runs/"+revised["id"],lambda result: result["status"]=="completed")
    history = c.get("/v1/session",params={**args,"include_ids":True}).json()
    child, = history[-1]["artifacts"]
    assert child["version"]==2 and child["parent_id"]==item["id"]
    assert c.get(download).content==response.content
    c.request("DELETE", f"/v1/conversations/{cid}", json={"confirm": True}).raise_for_status()
    assert c.get(download).status_code == 404
    assert c.get(library).content == response.content
    c.request("DELETE",library,json={"confirm":True}).raise_for_status()
    assert c.get(library).status_code==404
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM chat_artifacts").fetchone() == (0,)


def test_fifty_mb_attachment_round_trip_and_model_excerpt(team):
    import hashlib

    c, path = team
    cid = c.post("/v1/conversations", json={"name": "Large files"}).raise_for_status().json()["id"]
    files = f"/v1/conversations/{cid}/files"
    params = {"name": "large.txt"}
    block = b"abc\n" * (65536 // 4)
    end = b"private-tail"

    def body(size, prefix=b""):
        yield prefix
        remaining = size - len(prefix) - len(end)
        for _ in range(remaining // len(block)):
            yield block
        yield block[:remaining % len(block)]
        yield end

    prefix = b"a" * (65536 - 1) + "è".encode()
    response = c.post(files, params=params, content=body(50_000_000, prefix))
    item = response.raise_for_status().json()
    assert item["size"] == 50_000_000
    assert c.post(files, params=params, content=body(50_000_001)).status_code == 413
    assert c.get(files).json() == [item]
    download = c.get(files + "/" + item["id"]).raise_for_status()
    digest = hashlib.sha256()
    for part in body(50_000_000, prefix):
        digest.update(part)
    assert download.headers["content-length"] == "50000000"
    assert hashlib.sha256(download.content).digest() == digest.digest()

    def upstream(request):
        text = json.loads(request.content)["messages"][-1]["content"]
        assert "Only the first 64 KiB are included" in text
        assert "private-tail" not in text and "�" not in text
        return httpx.Response(200, content=chunk("Read excerpt", "stop"))

    c.app.state.router.providers = [asyncio.run(provider("fixture", upstream))]
    run = c.post("/v1/runs", json={
        "prompt": "Summarize", "conversation_id": cid, "file_id": item["id"],
    }).raise_for_status().json()["id"]
    wait(c, f"/v1/runs/{run}", lambda result: result["status"] == "completed")
    c.request("DELETE", "/v1/conversations/" + cid, json={"confirm": True}).raise_for_status()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM chat_file_parts").fetchone() == (0,)


def test_schema_21_attachment_remains_downloadable(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.database.store import MIGRATIONS
    from app.main import create_app

    path = tmp_path / "schema-21.sqlite3"
    with sqlite3.connect(path) as db:
        for migration in sorted(MIGRATIONS.glob("*.sql"))[:21]:
            db.executescript(migration.read_text())
        db.executescript("""
            PRAGMA user_version=21;
            INSERT INTO conversations(id,creator,name) VALUES('thread','owner','Old chat');
            INSERT INTO chat_files(id,conversation_id,author,name,content)
            VALUES('file','thread','owner','legacy.txt',X'6C6567616379');
        """)
    config = Settings(SecretStr("fixture-owner"), path, ())
    with TestClient(create_app(config), headers={"Authorization": "Bearer fixture-owner"}) as c:
        assert c.get("/v1/conversations/thread/files").json() == [
            {"id": "file", "name": "legacy.txt", "size": 6},
        ]
        assert c.get("/v1/conversations/thread/files/file").content == b"legacy"


def test_member_selects_a_route_for_shared_default_and_managed_chat(team):
    from test_managed_agents import account, create, publish

    c, _ = team
    member_id, member = account(c, "member")
    viewer_id, viewer = account(c, "viewer")
    _, outsider = account(c, "member")
    routes_used = []

    def transport(name):
        def respond(request):
            routes_used.append(name)
            return httpx.Response(200, content=chunk("Reply from " + name, "stop"))
        return respond

    c.app.state.router.providers = [asyncio.run(provider(name, transport(name))) for name in ("first", "second")]
    pid = c.post("/v1/projects", json={"name":"Shared work", "confirm":True}).raise_for_status().json()["id"]
    for user in (member_id, viewer_id):
        c.put(f"/v1/projects/{pid}/members/{user}", json={"enabled":True,"confirm":True}).raise_for_status()
    cid = c.post("/v1/conversations", json={"name":"Shared", "project_id":pid}).raise_for_status().json()["id"]
    options = f"/v1/conversations/{cid}/routes?project_id={pid}"
    first = {"provider":"first","model":"free"}
    second = {"provider":"second","model":"free"}
    c.put(options, json=first).raise_for_status()
    details = {"project_id":pid, "conversation_id":cid, "prompt":"Compare routes", "route":second}
    assert c.put(options, headers=member, json=second).status_code == 403
    assert c.post("/v1/runs", headers=viewer, json=details).status_code == 403
    assert c.post("/v1/runs", headers=outsider, json=details).status_code == 404
    assert c.post("/v1/runs", headers=member, json={**details,"route":{"provider":"second","model":"arbitrary"}}).status_code == 422

    def run(payload, expected):
        reply = c.post("/v1/runs", headers=member, json=payload).raise_for_status().json()
        url = "/v1/runs/" + reply["id"]
        for _ in range(200):
            result = c.get(url, headers=member).raise_for_status().json()
            if result["status"] == "completed":
                assert routes_used[-1] == expected
                return
            time.sleep(.02)
        raise AssertionError(result)

    run(details, "second")
    assert c.get(options, headers=member).json()["preferred"] == ["first","free"]
    run({**details, "route": {}}, "first")
    assert c.get("/v1/conversations/route-options", headers=member).json()["choices"] == [["first","free"],["second","free"]]
    run({"prompt":"Default chat", "route":second}, "second")

    aid = create(c, routes=[["first","free"]])
    publish(c, aid, "public")
    private = c.post("/v1/conversations", headers=member,
                     json={"name":"Managed", "agent_id":aid}).raise_for_status().json()["id"]
    assert c.get(f"/v1/conversations/{private}/routes", headers=member).json()["choices"] == [["first","free"]]
    assert c.get("/v1/conversations/route-options", headers=member, params={"agent_id":aid}).json()["choices"] == [["first","free"]]
    assert c.post("/v1/runs", headers=member, json={"conversation_id":private, "prompt":"Managed", "route":second}).status_code == 422
    run({"conversation_id":private, "prompt":"Managed", "route":first}, "first")
