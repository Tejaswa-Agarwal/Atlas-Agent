from dataclasses import replace
import json
import os
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ProviderConfig, Settings
from app.main import create_app
from app.tools import workspace
from test_chat_runs import wait
from test_managed_agents import create


@pytest.fixture
def scenario(tmp_path):
    token = SecretStr("test-controller")
    config = Settings(token, tmp_path/"atlas.db", (ProviderConfig("fake","https://model.test","test",token),),
                      search_url="https://search.test/search")
    planned = SimpleNamespace(calls=[], definitions=[], github_calls=[], github_status=200, search_calls=[], search_status=200, malformed_search=False)
    def upstream(request):
        if request.url.host == "search.test":
            assert request.url.path == "/search"
            assert request.url.params["format"] == "json"
            assert request.url.params["q"] in {"calendar reform", "weather"}
            planned.search_calls.append(request.url.params["q"])
            if planned.search_status != 200:
                return httpx.Response(planned.search_status, text="upstream diagnostic")
            if planned.malformed_search:
                return httpx.Response(200, json={"results": {}})
            return httpx.Response(200,json={"results":[None, {"url":"http://[invalid"},
                {"url":"https://example.org/calendar","title":"Calendar","content":"history"}]})
        if request.url.host == "api.github.com":
            assert request.url.path in {"/repos/example/atlas", "/repos/github/docs"}
            planned.github_calls.append(request.url.path)
            if planned.github_status != 200:
                return httpx.Response(planned.github_status, text="upstream diagnostic")
            assert "authorization" not in request.headers
            return httpx.Response(200,json={"full_name":"example/atlas","description":"Project","html_url":"https://github.com/example/atlas",
                                            "default_branch":"main","open_issues_count":3,"archived":False})
        body = json.loads(request.content)
        planned.definitions = [t["function"]["name"] for t in body.get("tools", [])]
        if body["messages"][-1]["role"] == "tool":
            msg = {"content": body["messages"][-1]["content"]}
        else:
            tool, args = planned.calls.pop()
            msg = {"tool_calls":[{"id":"a","type":"function","function":{"name":tool,"arguments":json.dumps(args)}}]}
        if body.get("stream"):
            if "tool_calls" in msg and tool not in planned.definitions:
                msg = {"content": "Web search is unavailable."}
            if "tool_calls" in msg:
                msg["tool_calls"][0]["index"] = 0
            finish = "tool_calls" if "tool_calls" in msg else "stop"
            frame = {"choices": [{"delta": msg, "finish_reason": finish}]}
            return httpx.Response(200, text="data: " + json.dumps(frame) + "\n\n")
        return httpx.Response(200,json={"choices":[{"message":msg}]})
    with TestClient(create_app(config,httpx.MockTransport(upstream)),headers={"Authorization":"Bearer test-controller"}) as client:
        def invoke(tool, args, headers=None, pid=None):
            planned.calls.append((tool,args))
            response = client.post("/v1/session",json={"prompt":"Use tool","use_tools":True,"project_id":pid},headers=headers)
            response.raise_for_status()
            answer = response.json()
            return json.loads(answer["reply"]), answer["write_proposals"]
        yield client, invoke, planned, config


def test_private_files_approval_and_idempotency(scenario):
    c, tool, _, cfg = scenario
    args = {"name":"agenda.md","content":"Meeting at noon"}
    result, ids = tool("file_write",args)
    assert len(ids)==1 and ids[0] in result["result"]
    assert not (cfg.database.parent/"workspaces").exists()
    endpoint = "/v1/write-proposals/" + ids[0]
    assert c.get(endpoint).json()["content"] == args["content"]
    assert c.post(endpoint+"/decision",json={"approve":True,"confirm":False}).status_code == 422
    other = c.post("/v1/users",json={"confirm":True,"name":"Bob"}).json()
    headers = {"Authorization":"Bearer "+other["token"]}
    assert c.get(endpoint,headers=headers).status_code == 404
    assert c.post(endpoint+"/decision",headers=headers,json={"approve":True,"confirm":True}).status_code == 404
    for _ in range(2):
        assert c.post(endpoint+"/decision",json={"approve":True,"confirm":True}).json() == {"status":"applied"}
    assert tool("file_read",{"name":"agenda.md"})[0]["result"] == args["content"]
    assert json.loads(tool("file_list",{})[0]["result"]) == ["agenda.md"]
    assert json.loads(tool("file_list",{},headers)[0]["result"]) == []
    assert tool("file_read",{"name":"agenda.md"},headers)[0]["outcome"] == "failed"
    _, conflict = tool("file_write",{**args,"content":"different"})
    assert c.post(f"/v1/write-proposals/{conflict[0]}/decision",json={"approve":True,"confirm":True}).status_code == 409
    assert c.post(f"/v1/write-proposals/{conflict[0]}/decision",json={"approve":False,"confirm":True}).json()["status"] == "declined"
    assert tool("file_read",{"name":"agenda.md"})[0]["result"] == args["content"]


def test_project_revocation_and_admin_tool_roles(scenario):
    c, tool, plan, _ = scenario
    user = c.post("/v1/users",json={"name":"Alice","confirm":True}).json()
    h = {"Authorization":"Bearer "+user["token"]}
    pid = c.post("/v1/projects",json={"name":"P","confirm":True}).json()["id"]
    url = f"/v1/projects/{pid}/members/{user['id']}"
    c.put(url,json={"confirm":True,"enabled":True}).raise_for_status()
    denied,_ = tool("terminal_diagnostic",{"operation":"uptime"},h,pid)
    assert "terminal_diagnostic" not in plan.definitions and denied["outcome"]=="denied"
    _, ids = tool("file_write",{"name":"notes.txt","content":"P"},h,pid)
    c.put(url,json={"confirm":True,"enabled":False}).raise_for_status()
    assert c.get("/v1/write-proposals",headers=h).json()==[]
    assert c.post(f"/v1/write-proposals/{ids[0]}/decision",headers=h,json={"approve":True,"confirm":True}).status_code == 404


def test_integrations_and_diagnostics(scenario):
    _, tool, _, _ = scenario
    assert "example/atlas" in tool("github_repository",{"owner":"example","repo":"atlas"})[0]["result"]
    assert "Calendar" in tool("web_search",{"query":"calendar reform"})[0]["result"]
    assert "architecture" in tool("system_info",{})[0]["result"]
    outcome = tool("terminal_diagnostic",{"operation":"architecture"})[0]
    assert outcome == {"outcome":"success","result":os.uname().machine}
    assert tool("terminal_diagnostic",{"operation":"arbitrary command"})[0]["outcome"] == "invalid"
    assert tool("file_read",{"name":"../notes.txt"})[0]["outcome"] == "invalid"


def test_github_connector_honors_installation_policy(scenario):
    client, tool, planned, _ = scenario
    check = "/v1/integrations/github/test"
    policy = "/v1/agent-settings/tools/github.read?scope=installation"
    approved = {"confirm": True}
    member = client.post("/v1/users", json={**approved, "name": "Member"}).json()
    admin = client.post("/v1/users", json={**approved, "name": "Admin", "role": "admin"}).json()

    def headers(user):
        return {"Authorization": "Bearer " + user["token"]}

    assert client.post(check, json=approved, headers=headers(member)).status_code == 403
    assert client.put(policy, json={**approved, "restricted": True}, headers=headers(admin)).status_code == 403
    assert planned.github_calls == []
    assert client.post(check, json=approved, headers=headers(admin)).json() == {"reachable": True}
    assert planned.github_calls == ["/repos/github/docs"]

    client.put(policy, json={**approved, "restricted": True}).raise_for_status()
    assert client.post(check, json=approved).status_code == 409
    args = {"owner": "example", "repo": "atlas"}
    assert tool("github_repository", args, headers(member))[0]["outcome"] == "denied"
    assert "github_repository" not in planned.definitions
    assert planned.github_calls == ["/repos/github/docs"]

    client.put(policy, json={**approved, "restricted": False}).raise_for_status()
    assert tool("github_repository", args, headers(member))[0]["outcome"] == "success"
    assert "github_repository" in planned.definitions
    planned.github_status = 429
    assert client.post(check, json=approved).status_code == 429
    planned.github_status = 503
    failed = client.post(check, json=approved)
    assert failed.status_code == 502
    assert "upstream diagnostic" not in failed.text


def test_searxng_connector_honors_installation_policy(scenario):
    client, tool, planned, config = scenario
    check = "/v1/integrations/searxng/test"
    policy = "/v1/agent-settings/tools/web.search?scope=installation"
    approved = {"confirm": True}
    member = client.post("/v1/users", json={**approved, "name": "Member"}).json()
    admin = client.post("/v1/users", json={**approved, "name": "Admin", "role": "admin"}).json()

    def headers(user):
        return {"Authorization": "Bearer " + user["token"]}

    assert client.post(check, json=approved, headers=headers(member)).status_code == 403
    assert client.put(policy, json={**approved, "restricted": True}, headers=headers(admin)).status_code == 403
    assert client.post(check, json={**approved, "query": "private input"}).status_code == 422
    assert planned.search_calls == []
    assert client.post(check, json=approved, headers=headers(admin)).json() == {"reachable": True}

    client.put(policy, json={**approved, "restricted": True}).raise_for_status()
    assert client.post(check, json=approved).status_code == 409
    args = {"query": "calendar reform"}
    assert tool("web_search", args, headers(member))[0]["outcome"] == "denied"
    assert "web_search" not in planned.definitions
    assert planned.search_calls == ["weather"]

    client.put(policy, json={**approved, "restricted": False}).raise_for_status()
    assert tool("web_search", args, headers(member))[0]["outcome"] == "success"
    assert "web_search" in planned.definitions
    planned.search_status = 429
    assert client.post(check, json=approved).status_code == 429
    planned.search_status = 403
    failed = client.post(check, json=approved)
    assert failed.status_code == 502
    assert "upstream diagnostic" not in failed.text
    assert "json format" in failed.json()["detail"]
    denied, _ = tool("web_search", args, headers(member))
    assert denied["outcome"] == "failed" and "json format" in denied["result"]
    planned.search_status = 200
    planned.malformed_search = True
    assert client.post(check, json=approved).status_code == 502

    unconfigured = replace(config, database=config.database.with_name("unconfigured.db"), search_url=None)
    with TestClient(create_app(unconfigured), headers=client.headers) as empty:
        assert empty.post(check, json=approved).status_code == 409
        installation = empty.get("/v1/agent-settings?scope=installation").json()
        assert installation["tools"]["web.search"] == ["search configuration"]


def test_managed_chat_search_requires_agent_and_installation_permission(scenario):
    client, _, planned, _ = scenario
    policy = "/v1/agent-settings/tools/web.search?scope=installation"
    for enabled, restricted, expected in ((False, False, "denied"), (True, False, "success"),
                                           (True, True, "denied")):
        client.put(policy, json={"confirm": True, "restricted": restricted}).raise_for_status()
        agent = create(client, grants=["web.search"] if enabled else [])
        thread = client.post("/v1/conversations", json={"name": "Agent search", "agent_id": agent}).raise_for_status().json()
        planned.calls.append(("web_search", {"query": "calendar reform"}))
        response = client.post("/v1/runs", json={"prompt": "Search calendars", "use_tools": True,
                                                  "conversation_id": thread["id"]})
        rid = response.raise_for_status().json()["id"]
        finished = wait(client, "/v1/runs/" + rid, lambda state: state["status"] == "completed")
        values = [event["value"] for event in finished["events"]]
        if expected == "success":
            assert "web_search · success" in values
        else:
            assert "Web search is unavailable." in values
            assert not any(event["kind"] == "tool" for event in finished["events"])
    assert planned.search_calls == ["calendar reform"]


@pytest.mark.parametrize(("value", "expected"), [
    (" https://search.test/ ", "https://search.test/search"),
    ("http://127.0.0.1:8888", "http://127.0.0.1:8888/search"),
    ("https://search.test/searx/search/", "https://search.test/searx/search"),
])
def test_searxng_search_url_normalizes_common_inputs(tmp_path, monkeypatch, value, expected):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ATLAS_SEARCH_URL", value)
    assert Settings.load().search_url == expected


def test_filesystem_boundaries(tmp_path):
    outside = tmp_path/"outside"
    outside.write_text("private")
    with workspace.directory(tmp_path/"db","u",None) as fd:
        os.symlink(outside,"link.txt",dir_fd=fd)
        os.link(outside,"hard.txt",dst_dir_fd=fd)
        os.mkfifo("fifo.txt",dir_fd=fd)
        for name in ("link.txt","hard.txt","fifo.txt"):
            with pytest.raises((ValueError,OSError)):
                workspace.read_text(fd,name)
            with pytest.raises((ValueError,OSError)):
                workspace.publish(fd,"id",name,"changed")
        assert workspace.listing(fd)==[]
    assert outside.read_text()=="private"


def test_proposal_expiry_and_no_argument_substitution(scenario):
    import sqlite3
    c, tool, _, cfg = scenario
    _, ids = tool("file_write",{"name":"a.txt","content":"approved text"})
    url = f"/v1/write-proposals/{ids[0]}/decision"
    assert c.post(url,json={"approve":True,"confirm":True,"content":"different"}).status_code == 422
    with sqlite3.connect(cfg.database) as db:
        db.execute("UPDATE write_proposals SET expires=0 WHERE id=?", (ids[0],))
    assert c.post(url,json={"approve":True,"confirm":True}).status_code == 409
    assert c.get("/v1/write-proposals").json()==[]


def test_reviewed_edits_and_stale_approval(scenario):
    client, tool, _, _ = scenario
    def propose(text, edit):
        _, ids = tool("file_write", {"name":"notes.md","content":text,"replace_existing":edit})
        return "/v1/write-proposals/" + ids[0]
    def approve(url):
        return client.post(url+"/decision",json={"confirm":True,"approve":True})

    approve(propose("first",False)).raise_for_status()
    a = propose("second",True)
    b = propose("third",True)
    assert client.get(a).json()["original_content"] == "first"
    approve(a).raise_for_status()
    assert approve(b).status_code == 409
    assert tool("file_read",{"name":"notes.md"})[0]["result"] == "second"


def test_browser_risk_policy_and_inline_review(scenario):
    import time

    client, _, plan, _ = scenario
    member = client.post("/v1/users", json={"name": "Another user", "confirm": True}).json()
    other = {"Authorization": "Bearer " + member["token"]}
    thread = client.post("/v1/conversations", json={"name": "Personal files"}).json()["id"]

    def start(tool, args):
        plan.calls.append((tool, args))
        response = client.post("/v1/runs", json={
            "prompt": "Run file tool", "conversation_id": thread, "use_tools": True, "wait_for_approval": True,
        })
        return response.raise_for_status().json()["id"]

    def pending(rid):
        for _ in range(100):
            result = client.get("/v1/write-proposals", params={"request_id": rid}).json()
            if result:
                return result[0]["id"]
            time.sleep(.015)
        pytest.fail("The run did not request review")

    def completed(rid):
        return wait(client, "/v1/runs/" + rid, lambda value: value["status"] != "running")["status"] == "completed"

    name = "draft.md"
    rid = start("file_create", {"name": name, "content": "Original"})
    assert completed(rid)
    assert client.get("/v1/write-proposals", params={"request_id": rid}).json() == []
    assert client.get("/v1/workspace/" + name).json()["content"] == "Original"

    rid = start("file_create", {"name": name, "content": "Attempt overwrite"})
    assert completed(rid)
    assert client.get("/v1/workspace/" + name).json()["content"] == "Original"

    client.put("/v1/agent-settings/tools/files.create?scope=installation",
               json={"confirm": True, "restricted": True}).raise_for_status()
    rid = start("file_create", {"name": "blocked.md", "content": "Blocked"})
    assert completed(rid)
    assert "file_create" not in plan.definitions
    assert client.get("/v1/workspace/blocked.md").status_code == 404

    args = {"name": name, "content": "Updated", "replace_existing": True}
    rid = start("file_write", args)
    proposal = pending(rid)
    review = f"/v1/write-proposals/{proposal}"
    assert client.get("/v1/runs/" + rid).json()["status"] == "running"
    assert client.get(review).json()["original_content"] == "Original"
    assert client.get(review, headers=other).status_code == 404
    decision = {"approve": True, "confirm": True}
    assert client.post(review + "/decision", json=decision, headers=other).status_code == 404
    assert client.post(review + "/decision", json=decision).json() == {"status": "applied"}
    assert completed(rid)
    assert client.get("/v1/workspace/" + name).json()["content"] == "Updated"
    reply = client.get("/v1/session", params={"conversation_id": thread}).json()[-1]["reply"]
    assert "The user approved the change" in reply

    rid = start("file_write", {**args, "content": "Declined"})
    review = "/v1/write-proposals/" + pending(rid)
    assert client.post(review + "/decision", json={**decision, "approve": False}).json() == {"status": "declined"}
    assert completed(rid)
    assert client.get("/v1/workspace/" + name).json()["content"] == "Updated"

    rid = start("file_write", {**args, "content": "Cancelled"})
    review = "/v1/write-proposals/" + pending(rid)
    client.delete("/v1/runs/" + rid).raise_for_status()
    assert client.post(review + "/decision", json=decision).status_code == 409
    assert client.get("/v1/workspace/" + name).json()["content"] == "Updated"


def test_clearing_private_chat_keeps_other_scopes_and_existing_client_contract(scenario):
    client, _, _, _ = scenario
    member = client.post("/v1/users", json={"name": "Other account", "confirm": True}).json()
    other = {"Authorization": "Bearer " + member["token"]}
    private = client.post("/v1/conversations", json={"name": "My thread"}).json()["id"]
    project = client.post("/v1/projects", json={"name": "Shared team", "confirm": True}).json()["id"]
    shared = client.post("/v1/conversations", json={"name": "Shared thread", "project_id": project}).json()["id"]
    old = "/v1/conversations/earlier-history"
    for scope, auth in (({}, None), ({}, other), ({"conversation_id": private}, None),
                        ({"conversation_id": shared, "project_id": project}, None)):
        client.post("/v1/session", json={"prompt": "Who are you?", **scope}, headers=auth).raise_for_status()
    assert client.get(old, params={"q": "who are"}).json() == {"available": True}
    assert client.get(old, params={"q": "not present"}).json() == {"available": False}
    client.post(f"/v1/conversations/{private}/files?name=notes.txt", content=b"private").raise_for_status()
    clear = "/v1/conversations/clear-history"
    confirmation = {"confirm": True}
    assert client.post(clear, params={"conversation_id": private}, json=confirmation, headers=other).status_code == 404
    assert client.post(clear, params={"conversation_id": shared}, json=confirmation).status_code == 404
    client.post(clear, params={"conversation_id": private}, json=confirmation).raise_for_status()
    assert client.get("/v1/session", params={"conversation_id": private}).json() == []
    assert client.get(f"/v1/conversations/{private}").json()["name"] == "My thread"
    assert client.get(f"/v1/conversations/{private}/files").json() == []
    assert client.get(old).json() == {"available": True}
    client.post(clear, json=confirmation).raise_for_status()
    assert client.get(old).json() == {"available": False}
    assert client.get(old, headers=other).json() == {"available": True}
    assert len(client.get("/v1/session", params={"project_id": project, "conversation_id": shared}).json()) == 1


def test_searxng_fallback_uses_only_operator_routes_and_preserves_policy(tmp_path):
    token = SecretStr("test-search-fallback")
    config = Settings(token,tmp_path/"atlas.db",(),
                      search_url="https://primary.search.test/search",
                      search_fallback_url="https://backup.search.test/search")
    calls = []
    status = {"primary.search.test":429,"backup.search.test":200}

    def upstream(request):
        calls.append(request.url.host)
        assert request.url.path == "/search" and request.url.params["q"] == "weather"
        assert "authorization" not in request.headers and "cookie" not in request.headers
        return httpx.Response(status[request.url.host],json={"results":[]},headers={"Location":"https://other.test/search"})

    check = "/v1/integrations/searxng/test"
    approved = {"confirm":True}
    with TestClient(create_app(config,httpx.MockTransport(upstream)),headers={"Authorization":"Bearer "+token.get_secret_value()}) as client:
        result = client.post(check,json=approved).raise_for_status()
        assert result.json() == {"reachable":True,"fallback":True,"primary_issue":"SearXNG rate limit reached. Try again later."}
        assert calls == ["primary.search.test","backup.search.test"]
        calls.clear()
        status["primary.search.test"] = 302
        result = client.post(check,json=approved)
        assert result.status_code == 502 and "redirects" in result.json()["detail"]
        assert calls == ["primary.search.test"]
        calls.clear()
        status.update({"primary.search.test":503,"backup.search.test":429})
        result = client.post(check,json=approved)
        assert result.status_code == 429 and "Fallback search failed." in result.text
        assert "search.test" not in result.text
        calls.clear()
        client.put("/v1/agent-settings/tools/web.search?scope=installation",
                   json={**approved,"restricted":True}).raise_for_status()
        assert client.post(check,json=approved).status_code == 409
        assert calls == []


def test_search_tool_observes_shared_deadline_and_cancellation():
    import asyncio
    from app.tools.integrations import Search, SearchUnavailable, search_with_fallback, search_tool

    async def check():
        calls = []
        entered = asyncio.Event()
        settings = SimpleNamespace(search_url="https://primary.test/search",search_fallback_url="https://backup.test/search")

        async def upstream(request):
            calls.append(request.url.host)
            if request.url.host == "primary.test":
                await asyncio.sleep(1)
            return httpx.Response(200,json={"results":[{"url":"https://example.org/page","title":"Fallback result"}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            result,issue = await search_with_fallback(client,settings,Search(query="fixture"),timeout=.15)
        assert json.loads(result)[0]["title"] == "Fallback result"
        assert "timeout" in issue and calls == ["primary.test","backup.test"]

        async def slow(request):
            calls.append(request.url.host)
            entered.set()
            await asyncio.sleep(1)
            raise AssertionError("Search should have timed out or been cancelled")

        async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as client:
            calls.clear()
            with pytest.raises(SearchUnavailable,match="combined deadline"):
                await search_with_fallback(client,settings,Search(query="fixture"),timeout=.15)
            assert calls == ["primary.test","backup.test"]

            calls.clear()
            entered.clear()
            tool = search_tool(SimpleNamespace(settings=settings,tool_client=client))
            task = asyncio.create_task(tool.handler(Search(query="fixture")))
            await asyncio.wait_for(entered.wait(),timeout=1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert calls == ["primary.test"]

    asyncio.run(check())


def test_search_fallback_requires_a_distinct_primary(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ATLAS_SEARCH_URL",raising=False)
    monkeypatch.setenv("ATLAS_SEARCH_FALLBACK_URL","https://backup.example/")
    with pytest.raises(ValueError,match="distinct primary"):
        Settings.load()
    monkeypatch.setenv("ATLAS_SEARCH_URL","https://backup.example/search")
    with pytest.raises(ValueError,match="distinct primary"):
        Settings.load()
    monkeypatch.setenv("ATLAS_SEARCH_URL","https://primary.example/search")
    assert Settings.load().search_fallback_url == "https://backup.example/search"
