import json
import time

from hashlib import sha256

from test_chat_runs import wait
from test_custom_http import TOOL, definition, provider as http_provider, review, service, approve
from test_executables import BASE as EXECUTABLES, PROGRAM, isolation
from test_durable_chat_tasks import begin, controller, frame, observe
from test_managed_agents import account, create, publish, thread
from test_mcp import BASE, remote
from test_skills import package


def model(request):
    body = json.loads(request.content)
    message = body["messages"][-1]
    if message["role"] == "tool":
        return frame(json.loads(message["content"])["result"])
    for item in body.get("tools",[]):
        name = item["function"]["name"]
        if name.startswith("mcp_"):
            if "mutate" in name:
                return frame(tool=name,arguments={"query":"cobalt"})
            return frame(tool=name,arguments={"query":"hold" if "hold" in message["content"] else "cobalt"})
        if name.startswith("skill_"):
            return frame(tool=name,arguments={})
    return frame("No scoped capability.")


def grant(client, agent, kind, name, *, server="", mode="read", enabled=True, headers=None):
    return client.put(f"/v1/agents/manage/{agent}/capabilities",headers=headers,
                      json={"kind":kind,"server":server,"name":name,"mode":mode,"enabled":enabled,"confirm":True})


def ask(client,cid,auth,prompt,**extra):
    response = client.post("/v1/runs",headers=auth,
                           json={"conversation_id":cid,"prompt":prompt,"use_tools":True,**extra})
    rid = response.raise_for_status().json()["id"]
    wait(client,f"/v1/runs/{rid}",lambda item:item["status"]=="completed",headers=auth)
    return client.get("/v1/session",params={"conversation_id":cid},headers=auth).raise_for_status().json()[-1]["reply"]


def test_managed_mcp_requires_both_grants_and_read_only(controller,remote):
    _,start = controller
    endpoint,calls = remote
    with start(model,mcp_http_endpoints=(endpoint,)) as client:
        a,alice = account(client,"member")
        _,bob = account(client,"member")
        aid = create(client,grants=["mcp.read"])
        other = create(client,name="Other",grants=["mcp.read"])
        for agent in (aid,other):
            publish(client,agent,"public")
        cid = thread(client,aid,alice).raise_for_status().json()["id"]
        second = thread(client,aid,bob).raise_for_status().json()["id"]
        wrong_agent = thread(client,other,alice).raise_for_status().json()["id"]
        path = BASE+"/catalog"
        client.put(path,json={"transport":"http","target":endpoint,"enabled":True,"confirm":True,
                             "credentials":{"Authorization":"Bearer fixture-remote-only"}}).raise_for_status()
        client.post(path+"/refresh",json={"confirm":True}).raise_for_status()
        access = {"scope":"personal","subject":a,"tool":"lookup_cobalt","enabled":True,"confirm":True}
        client.put(path+"/grants",json=access).raise_for_status()
        assert ask(client,cid,alice,"Lookup cobalt") == "No scoped capability."
        assert grant(client,aid,"mcp","mutate",server="catalog").status_code == 409
        assert grant(client,aid,"mcp","lookup_cobalt",server="catalog",headers=alice).status_code == 403
        grant(client,aid,"mcp","lookup_cobalt",server="catalog").raise_for_status()
        assert ask(client,second,bob,"Lookup cobalt") == "No scoped capability."
        assert ask(client,wrong_agent,alice,"Lookup cobalt") == "No scoped capability."
        _,rid = begin(client,"Lookup cobalt",cid=cid,auth=alice,tools=True)
        observe(client,rid,lambda task:task["status"]=="succeeded",auth=alice)
        assert calls == ["cobalt"]
        grant(client,aid,"mcp","lookup_cobalt",server="catalog",enabled=False).raise_for_status()
        assert ask(client,cid,alice,"Lookup cobalt") == "No scoped capability."
        assert calls == ["cobalt"]
        grant(client,aid,"mcp","lookup_cobalt",server="catalog").raise_for_status()
        started = client.post("/v1/runs",headers=alice,json={"conversation_id":cid,"prompt":"Lookup cobalt hold",
                              "use_tools":True}).raise_for_status().json()["id"]
        deadline = time.monotonic()+5
        while len(calls)<2 and time.monotonic()<deadline:
            time.sleep(.02)
        assert calls == ["cobalt","hold"]
        grant(client,aid,"mcp","lookup_cobalt",server="catalog",enabled=False).raise_for_status()
        wait(client,f"/v1/runs/{started}",lambda item:item["status"]=="completed",headers=alice)
        latest = client.get("/v1/session",params={"conversation_id":cid},headers=alice).json()[-1]["reply"]
        assert "Tool access changed" in latest and "Catalog record hold" not in latest


def test_managed_skill_picker_is_scoped_and_version_pinned(controller):
    _,start = controller
    with start(model) as client:
        a,alice = account(client,"member")
        _,bob = account(client,"member")
        aid = create(client,grants=["skills.read"])
        publish(client,aid,"public")
        cid = thread(client,aid,alice).raise_for_status().json()["id"]
        content = "---\nname: scout-guide\ndescription: Guide for scoped notes.\n---\nPrivate fixture guidance."
        data = package(("SKILL.md",content))
        client.post("/v1/skills/import?confirm=true",content=data).raise_for_status()
        path = "/v1/skills/manage/scout-guide"
        client.put(path,json={"confirm":True,"enabled":True}).raise_for_status()
        access = {"scope":"personal","subject":a,"enabled":True,"confirm":True}
        client.put(path+"/grants",json=access).raise_for_status()
        catalog = "/v1/skills?agent_id="+aid
        assert client.get(catalog,headers=alice).json() == []
        assert client.post("/v1/runs",headers=alice,json={"conversation_id":cid,"prompt":"Help me",
                           "use_tools":True,"skill_id":"scout-guide"}).status_code == 404
        grant(client,aid,"skill","scout-guide").raise_for_status()
        assert [item["id"] for item in client.get(catalog,headers=alice).json()] == ["scout-guide"]
        assert client.get(catalog,headers=bob).json() == []
        assert "Private fixture guidance." in ask(client,cid,alice,"Help me",skill_id="scout-guide")
        client.post("/v1/skills/import?confirm=true&replace=true",content=data).raise_for_status()
        client.put(path,json={"confirm":True,"enabled":True}).raise_for_status()
        client.put(path+"/grants",json=access).raise_for_status()
        assert client.get(catalog,headers=alice).json() == []
        grant(client,aid,"skill","scout-guide").raise_for_status()
        assert [item["id"] for item in client.get(catalog,headers=alice).json()] == ["scout-guide"]


def test_managed_mcp_approval_binds_both_grants_and_job(controller,remote):
    _,start = controller
    endpoint,calls = remote
    with start(model,mcp_http_endpoints=(endpoint,)) as client:
        uid, member = account(client,"member")
        _, outsider = account(client,"member")
        aid = create(client,grants=["mcp.call"])
        publish(client,aid,"public")
        cid = thread(client,aid,member).raise_for_status().json()["id"]
        path = BASE+"/catalog"
        client.put(path,json={"transport":"http","target":endpoint,"enabled":True,"confirm":True,
                             "credentials":{"Authorization":"Bearer fixture-remote-only"}}).raise_for_status()
        client.post(path+"/refresh",json={"confirm":True}).raise_for_status()
        client.put(path+"/grants",json={"scope":"personal","subject":uid,"tool":"mutate",
                   "mode":"review","enabled":True,"confirm":True}).raise_for_status()
        options = {"server":"catalog","mode":"review"}
        grant(client,aid,"mcp","mutate",**options).raise_for_status()
        assert ask(client,cid,member,"mutate") == "No scoped capability."

        def waiting():
            _,rid = begin(client,"mutate",cid=cid,auth=member,tools=True)
            observe(client,rid,lambda task:task["status"]=="waiting_approval",auth=member)
            record, = client.get("/v1/write-proposals",params={"request_id":rid},headers=member).json()
            return rid, "/v1/write-proposals/"+record["id"]+"/decision"

        denied,proposal = waiting()
        decision = {"approve":True,"confirm":True}
        assert client.post(proposal,headers=outsider,json=decision).status_code == 404
        grant(client,aid,"mcp","mutate",enabled=False,**options).raise_for_status()
        grant(client,aid,"mcp","mutate",**options).raise_for_status()
        assert client.post(proposal,headers=member,json=decision).status_code == 403
        assert not calls
        client.post(proposal,headers=member,json={**decision,"approve":False}).raise_for_status()
        observe(client,denied,lambda task:task["status"]=="succeeded",auth=member)

        rid,proposal = waiting()
        client.post(proposal,headers=member,json=decision).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded",auth=member)
        assert calls == ["mutate:cobalt"]


def test_managed_http_approval_rechecks_tool_and_agent_grants(controller,service):
    _,start = controller
    url,calls,_,_ = service
    target = url+"/effect"
    with start(http_provider([]),custom_http_endpoints=(target,)) as client:
        uid, member = account(client,"member")
        aid = create(client,grants=["custom_http.call"])
        publish(client,aid,"public")
        cid = thread(client,aid,member).raise_for_status().json()["id"]
        client.put(TOOL,json=definition(target)).raise_for_status()
        client.put(TOOL+"/grants",json={"scope":"personal","subject":uid,"enabled":True,"confirm":True}).raise_for_status()
        assert ask(client,cid,member,"Dispatch cobalt") == "No HTTP tool."
        grant(client,aid,"http","dispatch-cobalt").raise_for_status()
        _,rid = begin(client,"Dispatch cobalt",cid=cid,auth=member,tools=True)
        proposal = review(client,rid,auth=member)
        grant(client,aid,"http","dispatch-cobalt",enabled=False).raise_for_status()
        grant(client,aid,"http","dispatch-cobalt").raise_for_status()
        assert approve(client,proposal,auth=member).status_code == 403
        assert not calls
        cid = thread(client,aid,member).raise_for_status().json()["id"]
        _,rid = begin(client,"Dispatch cobalt",cid=cid,auth=member,tools=True)
        approve(client,review(client,rid,auth=member),auth=member).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded",auth=member)
        assert len(calls) == 1


def test_managed_executable_requires_exact_profile_and_personal_grants(controller,tmp_path,isolation):
    _,start = controller
    script = tmp_path/"words.py"
    script.write_bytes(PROGRAM)
    spec = {"script":str(script),"sha256":sha256(PROGRAM).hexdigest(),"description":"Count words offline."}

    def provider(request):
        body = json.loads(request.content)
        if body["messages"][-1]["role"] == "tool":
            assert '"words": 3' in json.loads(body["messages"][-1]["content"])["result"]
            return frame("Counted three words.")
        name = next((item["function"]["name"] for item in body.get("tools",[])
                     if item["function"]["name"].startswith("execute_words_")),None)
        return frame(tool=name,arguments={"text":"one two three"}) if name else frame("No executable.")

    with start(provider,executable_profiles={"words":spec}) as client:
        uid,member = account(client,"member")
        aid = create(client,grants=["sandbox.run"])
        publish(client,aid,"public")
        cid = thread(client,aid,member).raise_for_status().json()["id"]
        grant(client,aid,"executable","words").raise_for_status()
        assert ask(client,cid,member,"Count words") == "No executable."
        client.put(EXECUTABLES+"/words/grants",json={"scope":"personal","subject":uid,"enabled":True,"confirm":True}).raise_for_status()
        assert ask(client,cid,member,"Count words") == "Counted three words."
        script.write_bytes(b"print('{}')")
        assert ask(client,cid,member,"Count words") == "No executable."


def test_managed_source_requires_live_sandbox_and_skill_grants(controller,isolation):
    _,start = controller
    profile = "python-sandbox"

    def model(request):
        body = json.loads(request.content)
        if body["messages"][-1]["role"] == "tool":
            return frame(json.loads(body["messages"][-1]["content"])["result"])
        for entry in body.get("tools",[]):
            name = entry["function"]["name"]
            if name.startswith("execute_python_sandbox_"):
                return frame(tool=name,arguments={"script":"scripts/count.py"})
        return frame("No sandbox available.")

    with start(model,python_sandbox=True) as client:
        uid,member = account(client,"member")
        _,outsider = account(client,"member")
        aid = create(client,grants=["sandbox.run","skills.read"])
        publish(client,aid,"public")
        cid = thread(client,aid,member).raise_for_status().json()["id"]
        skill = "count-guide"
        guide = "---\nname: count-guide\ndescription: Count items offline.\n---\nCount items."
        data = package(("SKILL.md",guide),("scripts/count.py","print(sum(range(10)))"))
        client.post("/v1/skills/import?confirm=true",content=data).raise_for_status()
        path = "/v1/skills/manage/"+skill
        client.put(path,json={"enabled":True,"confirm":True}).raise_for_status()
        access = {"scope":"personal","subject":uid,"enabled":True,"confirm":True}
        client.put(path+"/grants",json=access).raise_for_status()
        grant(client,aid,"skill",skill).raise_for_status()
        client.put(f"{EXECUTABLES}/{profile}/grants",json=access).raise_for_status()
        assert ask(client,cid,member,"Count via Python",skill_id=skill) == "No sandbox available."
        assert grant(client,aid,"executable",profile,headers=member).status_code == 403
        grant(client,aid,"executable",profile).raise_for_status()

        def waiting():
            created = client.post("/v1/runs",headers=member,json={"conversation_id":cid,"prompt":"Count via Python",
                                  "skill_id":skill,"use_tools":True,"execution":"background","wait_for_approval":True})
            rid = created.raise_for_status().json()["id"]
            observe(client,rid,lambda task:task["status"]=="waiting_approval",auth=member)
            item, = client.get("/v1/write-proposals",headers=member,params={"request_id":rid}).json()
            return rid,f"/v1/write-proposals/{item['id']}/decision"

        denied,decision = waiting()
        allow = {"confirm":True,"approve":True}
        assert client.post(decision,headers=outsider,json=allow).status_code in {403,404}
        grant(client,aid,"skill",skill,enabled=False).raise_for_status()
        grant(client,aid,"skill",skill).raise_for_status()
        assert client.post(decision,headers=member,json=allow).status_code == 403
        client.post(decision,headers=member,json={**allow,"approve":False}).raise_for_status()
        observe(client,denied,lambda task:task["status"] in {"succeeded","partially_completed","failed"},auth=member)
        rid,decision = waiting()
        client.post(decision,headers=member,json=allow).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded",auth=member)
        history = client.get("/v1/session",headers=member,params={"conversation_id":cid}).raise_for_status().json()
        assert "45" in history[-1]["reply"]
