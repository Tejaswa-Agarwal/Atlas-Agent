import asyncio
import json
import shutil
import socket
import sqlite3
import subprocess
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ProviderConfig, Settings
from app.main import create_app
from test_chat_runs import wait

TOKEN = SecretStr("fixture-controller-token")
BASE = "/v1/integrations/mcp"


def model(request):
    body = json.loads(request.content)
    if body["messages"][-1]["role"] == "tool":
        payload = json.loads(body["messages"][-1]["content"])
        message = {"content": payload["result"]}
    elif tool := next((entry["function"]["name"] for entry in body.get("tools",[]) if entry["function"]["name"].startswith("mcp_")), None):
        query = "hold" if "hold" in body["messages"][-1]["content"] else "cobalt"
        message = {"tool_calls":[{"id":"fixture","type":"function","function":{"name":tool,"arguments":json.dumps({"query":query})}}]}
    else:
        message = {"content":"No MCP capability in scope"}
    if body.get("stream"):
        calls = message.get("tool_calls",[])
        for index,call in enumerate(calls):
            call["index"] = index
        frame = {"choices":[{"delta":message,"finish_reason":"tool_calls" if calls else "stop"}]}
        return httpx.Response(200,text="data: " + json.dumps(frame) + "\n\n")
    return httpx.Response(200,json={"choices":[{"message":message}]})


def app_client(path, **options):
    settings = Settings(TOKEN,path,(ProviderConfig("fixture","https://model.test","test",TOKEN),),**options)
    return TestClient(create_app(settings,httpx.MockTransport(model)),
                      headers={"Authorization":"Bearer "+TOKEN.get_secret_value()})


@pytest.fixture
def remote():
    pytest.importorskip("mcp")
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations
    import uvicorn

    mcp = FastMCP("Atlas MCP fixture",stateless_http=True,json_response=True)
    calls = []

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False))
    async def lookup_cobalt(query: str) -> str:
        calls.append(query)
        if query == "hold":
            await asyncio.sleep(2)
        return f"Catalog record {query}."

    @mcp.tool()
    async def mutate(query: str) -> str:
        calls.append("mutate:" + query)
        if query == "hold":
            await asyncio.sleep(2)
        return "Mutation recorded."


    @mcp.resource("memo://fixture")
    def memo() -> str:
        return "Scope fixture resource"

    @mcp.prompt()
    def introduction() -> str:
        return "Scope fixture prompt"

    @mcp.prompt()
    def contextual(topic: str) -> str:
        return "Topic: " + topic

    app = mcp.streamable_http_app()

    async def authenticated(scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/token":
            from base64 import b64encode
            body = await receive()
            expected = b"Basic " + b64encode(b"atlas-fixture-client:fixture-oauth-secret")
            allowed = (dict(scope["headers"]).get(b"authorization") == expected
                       and body["body"] == b"grant_type=client_credentials&scope=catalog")
            await send({"type":"http.response.start","status":200 if allowed else 401,
                        "headers":[(b"content-type",b"application/json")]})
            await send({"type":"http.response.body","body":b'{"token_type":"Bearer","access_token":"fixture-remote-only"}'
                        if allowed else b'{"error":"invalid_client"}'})
            return
        if scope["type"] == "http" and scope["path"] == "/redirect":
            await send({"type":"http.response.start","status":307,"headers":[(b"location",b"/mcp")]})
            await send({"type":"http.response.body","body":b"Moved"})
            return
        if scope["type"] == "http" and dict(scope["headers"]).get(b"authorization") != b"Bearer fixture-remote-only":
            await send({"type":"http.response.start","status":401,"headers":[]})
            await send({"type":"http.response.body","body":b"Denied"})
            return
        await app(scope,receive,send)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        listener.listen()
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(authenticated,log_config=None, access_log=False,lifespan="on"))
        worker = threading.Thread(target=server.run,kwargs={"sockets":[listener]},daemon=True)
        worker.start()
        try:
            until = time.monotonic()+5
            while not server.started and time.monotonic() < until:
                time.sleep(.02)
            assert server.started
            yield f"http://127.0.0.1:{port}/mcp", calls
        finally:
            server.should_exit = True
            worker.join(5)


def test_remote_mcp_discovery_credentials_and_grants(tmp_path,remote):
    endpoint,calls = remote
    database = tmp_path/"atlas.db"
    with app_client(database,mcp_http_endpoints=(endpoint,)) as client:
        setup = {"transport":"http","target":endpoint,"enabled":True,"confirm":True,
                 "credentials":{"Authorization":"Bearer fixture-remote-only"}}
        server = client.put(BASE+"/catalog",json=setup).raise_for_status().json()
        assert server["has_credentials"] and "fixture-remote-only" not in json.dumps(server)
        forbidden = client.put(BASE+"/unsafe",json={**setup,"target":endpoint+"/unexpected"})
        assert forbidden.status_code == 422
        refreshed = client.post(BASE+"/catalog/refresh",json={"confirm":True}).raise_for_status().json()
        assert {item["name"]:item["read_only"] for item in refreshed["catalog"]["tools"]} == {"lookup_cobalt":True,"mutate":False}
        for kind, expected in (("resources","Scope fixture resource"),("prompts","Scope fixture prompt")):
            response = client.post(f"{BASE}/catalog/inspect/{kind}/0",json={"confirm":True}).raise_for_status()
            assert expected in response.json()["text"]
        prompts = refreshed["catalog"]["prompts"]
        index = prompts.index("contextual")
        inspect = f"{BASE}/catalog/inspect/prompts/{index}"
        assert client.post(inspect,json={"confirm":True}).status_code == 422
        assert client.post(inspect,json={"confirm":True,"prompt_name":"introduction"}).status_code == 409
        result = client.post(inspect,json={"confirm":True,"prompt_name":"contextual","arguments":{"topic":"cobalt"}})
        assert result.raise_for_status().json()["text"] == "Topic: cobalt"
        member = client.post("/v1/users",json={"name":"Member","confirm":True}).raise_for_status().json()
        headers = {"Authorization":"Bearer "+member["token"]}
        assert client.get(BASE,headers=headers).status_code == 403
        grant = {"scope":"personal","subject":member["id"],"tool":"lookup_cobalt","enabled":True,"confirm":True}
        assert client.put(BASE+"/catalog/grants",json={**grant,"tool":"mutate"}).status_code == 409

        def chat(auth=None):
            return client.post("/v1/chat",headers=auth,json={"use_tools":True,"messages":[{"role":"user","content":"Lookup cobalt with MCP"}]}).raise_for_status().json()["reply"]

        assert chat(headers) == "No MCP capability in scope"
        client.put(BASE+"/catalog/grants",json=grant).raise_for_status()
        assert "Catalog record cobalt" in chat(headers)
        assert chat() == "No MCP capability in scope" and calls == ["cobalt"]
        cid = client.post("/v1/conversations",headers=headers,json={"name":"MCP lookup"}).raise_for_status().json()["id"]
        started = client.post("/v1/runs",headers=headers,json={"execution":"background","conversation_id":cid,
                              "use_tools":True,"prompt":"MCP cobalt lookup"}).raise_for_status().json()
        wait(client, f"/v1/runs/{started['id']}",lambda item: item["status"] == "completed",headers=headers)
        transcript = client.get("/v1/session",params={"conversation_id":cid},headers=headers).raise_for_status().json()
        assert "Catalog record cobalt" in transcript[-1]["reply"] and calls == ["cobalt","cobalt"]
        assert client.get(f"/v1/runs/{started['id']}").status_code == 404
        client.put(BASE+"/catalog/grants",json={**grant,"enabled":False}).raise_for_status()
        assert chat(headers) == "No MCP capability in scope"
        activity = client.get(BASE+"/catalog/activity").raise_for_status().json()
        assert any(row["action"] == "call:lookup_cobalt" and row["outcome"] == "success" for row in activity)
        assert "fixture-remote-only" not in json.dumps(activity)
    with sqlite3.connect(database) as db:
        encrypted, = db.execute("SELECT encrypted_credentials FROM mcp_servers").fetchone()
        assert b"fixture-remote-only" not in encrypted


def test_remote_cancellation_reconnect_and_redirect_denial(tmp_path,remote):
    endpoint,calls = remote
    redirect = endpoint.removesuffix("/mcp") + "/redirect"
    with app_client(tmp_path/"atlas.db",mcp_http_endpoints=(endpoint,redirect)) as client:
        setup = {"transport":"http","target":endpoint,"enabled":True,"confirm":True,
                 "credentials":{"Authorization":"Bearer fixture-remote-only"}}
        client.put(BASE+"/catalog",json=setup).raise_for_status()
        client.put(BASE+"/moved",json={**setup,"target":redirect}).raise_for_status()
        blocked = client.post(BASE+"/moved/refresh",json={"confirm":True})
        assert blocked.status_code == 502 and "redirects" in blocked.json()["detail"]
        client.post(BASE+"/catalog/refresh",json={"confirm":True}).raise_for_status()
        client.put(BASE+"/catalog/grants",json={"scope":"personal","subject":"owner","tool":"lookup_cobalt",
                   "enabled":True,"confirm":True}).raise_for_status()
        rid = client.post("/v1/runs",json={"prompt":"MCP cobalt hold","use_tools":True}).raise_for_status().json()["id"]
        until = time.monotonic()+5
        while not calls and time.monotonic() < until:
            time.sleep(.02)
        assert calls == ["hold"]
        client.delete("/v1/runs/"+rid).raise_for_status()
        assert client.get("/v1/runs/"+rid).json()["status"] == "cancelled"
        assert any(item["outcome"] == "cancelled" for item in client.get(BASE+"/catalog/activity").json())
        response = client.post("/v1/chat",json={"use_tools":True,"messages":[{"role":"user","content":"MCP cobalt"}]})
        assert "Catalog record cobalt" in response.raise_for_status().json()["reply"] and calls == ["hold","cobalt"]


def test_mcp_import_is_inert_and_rejects_unapproved_transports(tmp_path):
    endpoint = "http://127.0.0.1:43199/mcp"
    with app_client(tmp_path/"atlas.db",mcp_http_endpoints=(endpoint,)) as client:
        def load(config):
            return client.post(BASE+"/import",json={"confirm":True,"configuration":json.dumps({"mcpServers":config})})

        assert load({"candidate":{"url":endpoint}}).raise_for_status().json() == {"imported":1}
        status = client.get(BASE).json()["servers"][0]
        assert not status["enabled"] and status["checked_at"] is None
        assert client.get(BASE+"/candidate/activity").json() == []
        assert load({"untrusted":{"command":"/bin/sh","args":["-c","id"]}}).status_code == 422
        assert load({"candidate":{"url":endpoint}}).status_code == 409


def test_local_stdio_isolation(tmp_path):
    pytest.importorskip("mcp")
    if not shutil.which("bwrap") or subprocess.run(["/usr/bin/bwrap","--unshare-all","--ro-bind","/usr","/usr",
                                                     "--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64","/usr/bin/true"],
                                                    capture_output=True).returncode != 0:
        pytest.skip("Linux namespace sandbox unavailable")
    root = tmp_path/"bundle"
    root.mkdir()
    (tmp_path/"controller-private.txt").write_text("private",encoding="utf-8")
    (root/"server.py").write_text("""
import errno
import json
import os
import socket
import sys

assert not os.path.exists(sys.argv[1])
assert not os.path.exists('/var/run/docker.sock')
assert 'ATLAS_API_TOKEN' not in os.environ
assert os.environ['FIXTURE_LABEL'] == 'dedicated-local-value'
try:
    socket.socket()
except OSError as exc:
    assert exc.errno == errno.EPERM
else:
    raise RuntimeError('unexpected socket access')
try:
    os.fork()
except OSError as exc:
    assert exc.errno == errno.EPERM
else:
    raise RuntimeError('unexpected process creation')

for line in sys.stdin:
    msg = json.loads(line)
    if 'id' not in msg:
        continue
    if msg['method'] == 'initialize':
        result = {'protocolVersion':msg['params']['protocolVersion'],'capabilities':{'tools':{}},
                  'serverInfo':{'name':'local','version':'1'}}
    elif msg['method'] == 'tools/list':
        result = {'tools':[{'name':'lookup_cobalt','description':'Cobalt lookup','inputSchema':{'type':'object',
                  'properties':{'query':{'type':'string'}},'required':['query']},
                  'annotations':{'readOnlyHint':True,'destructiveHint':False}}]}
    else:
        result = {'content':[{'type':'text','text':'Isolated lookup: '+msg['params']['arguments']['query']}]}
    print(json.dumps({'jsonrpc':'2.0','id':msg['id'],'result':result}),flush=True)
""",encoding="utf-8")
    profile = {"root":str(root),"command":"/usr/bin/python3",
               "args":["-I","-S","/tool/server.py",str(tmp_path/"controller-private.txt")],"env":["FIXTURE_LABEL"]}
    with app_client(tmp_path/"atlas.db",mcp_local_profiles={"fixture":profile}) as client:
        client.put(BASE+"/isolated",json={"transport":"stdio","target":"fixture","enabled":True,
                   "credentials":{"FIXTURE_LABEL":"dedicated-local-value"},"confirm":True}).raise_for_status()
        result = client.post(BASE+"/isolated/refresh",json={"confirm":True})
        assert result.status_code == 200, result.text
        client.put(BASE+"/isolated/grants",json={"scope":"personal","subject":"owner","tool":"lookup_cobalt",
                   "enabled":True,"confirm":True}).raise_for_status()
        chat = client.post("/v1/chat",json={"use_tools":True,"messages":[{"role":"user","content":"Lookup cobalt"}]})
        assert "Isolated lookup: cobalt" in chat.raise_for_status().json()["reply"]


def test_protected_mcp_review_restart_revocation_and_no_duplicate(tmp_path, remote):
    from test_durable_chat_tasks import begin, observe

    endpoint,calls = remote
    path = tmp_path/"atlas.db"

    def start():
        return app_client(path,mcp_http_endpoints=(endpoint,))

    catalog = BASE+"/catalog"
    grant = {"scope":"personal","subject":"owner","tool":"mutate","mode":"review","enabled":True,"confirm":True}

    def review(client,rid):
        observe(client,rid,lambda task: task["status"] == "waiting_approval")
        item = client.get("/v1/write-proposals",params={"request_id":rid}).raise_for_status().json()[0]
        assert item["kind"] == "tool"
        return "/v1/write-proposals/"+item["id"]

    with start() as client:
        client.put(catalog,json={"transport":"http","target":endpoint,"enabled":True,"confirm":True,
                                 "credentials":{"Authorization":"Bearer fixture-remote-only"}}).raise_for_status()
        client.post(catalog+"/refresh",json={"confirm":True}).raise_for_status()
        client.put(catalog+"/grants",json=grant).raise_for_status()
        assert client.post("/v1/chat",json={"use_tools":True,"messages":[{"role":"user","content":"mutate"}]}
                           ).raise_for_status().json()["reply"] == "No MCP capability in scope"
        _,rid = begin(client,"mutate hold",tools=True)
        decision = review(client,rid)
        preview = client.get(decision).raise_for_status().json()["content"]
        assert endpoint in preview and '"query": "hold"' in preview and "fixture-remote-only" not in preview
        assert not calls

    with start() as client:
        response = client.post(decision+"/decision",json={"confirm":True,"approve":True})
        response.raise_for_status()
        end = time.monotonic()+6
        while not calls and time.monotonic()<end:
            time.sleep(.02)
        assert calls == ["mutate:hold"]

    with start() as client:
        result = observe(client,rid,lambda task: task["status"]=="succeeded")
        assert result["progress"]=="Completed with warnings" and calls==["mutate:hold"]
        _,rid = begin(client,"mutate",tools=True)
        decision = review(client,rid)
        client.put(catalog+"/grants",json={**grant,"enabled":False}).raise_for_status()
        client.put(catalog+"/grants",json=grant).raise_for_status()
        assert client.post(decision+"/decision",json={"confirm":True,"approve":True}).status_code == 403
        assert calls==["mutate:hold"]


def test_catalog_paging_caps_entries_and_repeated_cursor():
    from types import SimpleNamespace
    from app.tools.mcp import catalog_pages

    calls = []
    async def fetch(cursor=None):
        calls.append(cursor)
        return SimpleNamespace(tools=list(range(20)) if cursor is None else list(range(20,30)), nextCursor="again")

    assert asyncio.run(catalog_pages(fetch,"tools")) == (list(range(24)),True)
    assert calls == [None,"again"]
    calls.clear()

    async def repeated(cursor=None):
        calls.append(cursor)
        return SimpleNamespace(tools=[cursor],nextCursor="again")

    assert asyncio.run(catalog_pages(repeated,"tools")) == ([None,"again"],True)
    assert calls == [None,"again"]


def test_reusable_approval_is_exact_and_revocable(tmp_path,remote):
    from test_durable_chat_tasks import begin, observe

    endpoint,calls = remote
    with app_client(tmp_path/"atlas.db",mcp_http_endpoints=(endpoint,)) as client:
        path = BASE+"/catalog"
        client.put(path,json={"transport":"http","target":endpoint,"enabled":True,"confirm":True,
                             "credentials":{"Authorization":"Bearer fixture-remote-only"}}).raise_for_status()
        client.post(path+"/refresh",json={"confirm":True}).raise_for_status()
        user = client.post("/v1/users",json={"name":"Member","confirm":True}).raise_for_status().json()
        member = {"Authorization":"Bearer "+user["token"]}
        grant = {"scope":"personal","subject":"owner","mode":"review","allow_reuse":True,"enabled":True,"confirm":True}
        assert client.put(path+"/grants",json={**grant,"tool":"mutate"}).status_code == 422
        client.put(path+"/grants",json={**grant,"tool":"lookup_cobalt"}).raise_for_status()
        client.put(path+"/grants",json={**grant,"tool":"lookup_cobalt","subject":user["id"]}).raise_for_status()

        def waiting(prompt="lookup cobalt",auth=None):
            _,rid = begin(client,prompt,tools=True,auth=auth)
            observe(client,rid,lambda task:task["status"]=="waiting_approval",auth=auth)
            record, = client.get("/v1/write-proposals",params={"request_id":rid},headers=auth).json()
            return rid, "/v1/write-proposals/"+record["id"]

        rid,proposal = waiting()
        assert client.get(proposal).json()["reusable"]
        client.post(proposal+"/decision",json={"approve":True,"remember":True,"confirm":True}).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        _,rid = begin(client,"lookup cobalt",tools=True)
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert calls == ["cobalt","cobalt"]
        waiting("lookup cobalt hold")
        waiting(auth=member)
        reusable, = client.get("/v1/write-proposals/reusable").json()
        assert client.get("/v1/write-proposals/reusable",headers=member).json() == []
        revoke = f"/v1/write-proposals/reusable/{reusable['id']}"
        assert client.request("DELETE",revoke,json={"confirm":True},headers=member).status_code == 404
        client.request("DELETE",revoke,json={"confirm":True}).raise_for_status()
        waiting()
        assert calls == ["cobalt","cobalt"]


def test_mcp_oauth_client_credentials_are_pinned_and_never_exposed(tmp_path,remote):
    endpoint,calls = remote
    url = endpoint.removesuffix("/mcp")+"/token"
    config = {"mcp_http_endpoints":(endpoint,),"mcp_oauth_endpoints":{endpoint:url}}
    path = BASE+"/oauth-catalog"
    auth = {"transport":"http","auth_kind":"oauth","target":endpoint,"enabled":True,"confirm":True}
    credentials = {"client_id":"atlas-fixture-client","client_secret":"fixture-oauth-secret","scope":"catalog"}
    database = tmp_path/"atlas.db"
    with app_client(database,**config) as client:
        assert client.put(path,json=auth).status_code == 422
        client.put(path,json={**auth,"credentials":{**credentials,"client_secret":"wrong-fixture"}}).raise_for_status()
        failed = client.post(path+"/refresh",json={"confirm":True})
        assert failed.status_code == 502 and "HTTP 401" in failed.text and "wrong-fixture" not in failed.text
        info = client.put(path,json={**auth,"credentials":credentials}).raise_for_status().json()
        assert info["auth_kind"]=="oauth" and "fixture-oauth-secret" not in json.dumps(info)
        catalog = client.post(path+"/refresh",json={"confirm":True}).raise_for_status().json()
        assert catalog["catalog"]["tools"] and "fixture-remote-only" not in json.dumps(catalog)
        client.put(path+"/grants",json={"scope":"personal","subject":"owner","tool":"lookup_cobalt",
                   "enabled":True,"confirm":True}).raise_for_status()
        result = client.post("/v1/chat",json={"use_tools":True,"messages":[{"role":"user","content":"lookup cobalt"}]})
        assert "Catalog record cobalt" in result.raise_for_status().json()["reply"]
        assert calls == ["cobalt"]
    with app_client(database,**{**config,"mcp_oauth_endpoints":{endpoint:url+"/changed"}}) as client:
        failed = client.post(path+"/refresh",json={"confirm":True})
        assert failed.status_code == 502 and "bound to a different token endpoint" in failed.text


@pytest.fixture
def legacy_mcp():
    pytest.importorskip("mcp")
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations
    import uvicorn

    server = FastMCP("Legacy fixture")
    calls = []

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False))
    def lookup_legacy(query: str) -> str:
        calls.append(query)
        return "Legacy fixture output"

    app = server.sse_app()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        listener.listen()
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        running = uvicorn.Server(uvicorn.Config(app,log_config=None, access_log=False))
        thread = threading.Thread(target=running.run,kwargs={"sockets":[listener]},daemon=True)
        thread.start()
        try:
            until = time.monotonic()+5
            while not running.started and time.monotonic()<until:
                time.sleep(.02)
            assert running.started
            yield origin+"/sse",origin+"/messages/",calls
        finally:
            running.should_exit = True
            thread.join(5)


def test_legacy_sse_enforces_explicit_message_path(tmp_path,legacy_mcp,caplog):
    caplog.set_level("INFO",logger="httpx")
    stream,messages,calls = legacy_mcp
    db = tmp_path/"atlas.db"
    path = BASE+"/legacy"
    record = {"transport":"http","http_mode":"sse","target":stream,"enabled":True,"confirm":True}
    with app_client(db,mcp_http_endpoints=(stream,),mcp_sse_endpoints={stream:messages}) as client:
        assert client.put(path,json=record).raise_for_status().json()["http_mode"] == "sse"
        catalog = client.post(path+"/refresh",json={"confirm":True}).raise_for_status().json()
        assert catalog["catalog"]["tools"][0]["name"] == "lookup_legacy"
        client.put(path+"/grants",json={"scope":"personal","subject":"owner","tool":"lookup_legacy",
                   "enabled":True,"confirm":True}).raise_for_status()
        result = client.post("/v1/chat",json={"use_tools":True,"messages":[{"role":"user","content":"lookup legacy"}]})
        assert "Legacy fixture output" in result.raise_for_status().json()["reply"]
        assert calls == ["cobalt"]
    with app_client(db,mcp_http_endpoints=(stream,),mcp_sse_endpoints={stream:messages+"unexpected"}) as client:
        changed = client.post(path+"/refresh",json={"confirm":True})
        assert changed.status_code == 502 and "message URL changed" in changed.text
        client.put(path,json=record).raise_for_status()
        denied = client.post(path+"/refresh",json={"confirm":True})
        assert denied.status_code == 502 and "unapproved message URL" in denied.text
        assert calls == ["cobalt"]
    assert "session_id=" not in caplog.text


def test_legacy_sse_transport_denies_unapproved_urls_and_query_keys():
    from app.tools.mcp_transport import LegacyEndpointTransport

    async def check():
        transport = LegacyEndpointTransport(httpx.URL("https://service.test/sse"),
                                            httpx.URL("https://service.test/messages"),"127.0.0.1")
        try:
            assert transport.allowed(httpx.Request("GET","https://service.test/sse"))
            assert transport.allowed(httpx.Request("POST","https://service.test/messages?session_id=fixture_1"))
            assert not transport.allowed(httpx.Request("POST","https://service.test/messages?session_id=fixture_2"))
            assert not transport.allowed(httpx.Request("POST","https://service.test/messages?other=fixture_1"))
            assert not transport.allowed(httpx.Request("POST","https://else.test/messages?session_id=fixture_1"))
        finally:
            await transport.aclose()

    asyncio.run(check())
