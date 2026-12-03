import asyncio
from dataclasses import replace
import json
import secrets
import sqlite3
import time
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings, ProviderConfig
from app.main import create_app
from app.workers.remote import once


@pytest.fixture
def setup(tmp_path):
    owner = SecretStr(secrets.token_hex(32))
    worker = SecretStr(secrets.token_hex(32))
    config = Settings(owner,tmp_path/"jobs.db",(ProviderConfig("fake","https://model.test","fake",owner),),
                      worker_token=worker)
    def open_app(handler, **overrides):
        app = create_app(replace(config,**overrides),httpx.MockTransport(handler))
        return TestClient(app,headers={"Authorization":"Bearer "+owner.get_secret_value()})
    return config, open_app, {"Authorization":"Bearer "+worker.get_secret_value()}


def reply(content):
    return httpx.Response(200,json={"choices":[{"message":{"content":content}}]})


def call_tool(name, args):
    return httpx.Response(200,json={"choices":[{"message":{"tool_calls":[{"type":"function","id":"x",
        "function":{"name":name,"arguments":json.dumps(args)}}]}}]})


def wait(client,jid,status):
    end = time.monotonic()+15
    while time.monotonic()<end:
        record = client.get("/v1/jobs/"+jid).json()
        if record["status"]==status:
            return record
        if record["status"] in {"failed","succeeded","cancelled"}:
            pytest.fail(str(record))
        time.sleep(0.06)
    pytest.fail(str(record))


def submit(client,**fields):
    r = client.post("/v1/jobs",json={"prompt":"hello world",**fields})
    r.raise_for_status()
    return r.json()["id"]


def test_schedule_cancel_and_acl(setup):
    _, factory, _ = setup
    with factory(lambda _: reply("ok")) as client:
        future = submit(client,run_at=int(time.time())+600)
        bob = client.post("/v1/users",json={"name":"Bob","confirm":True}).json()
        h = {"Authorization":"Bearer "+bob["token"]}
        assert client.get(f"/v1/jobs/{future}",headers=h).status_code==404
        assert client.post(f"/v1/jobs/{future}/cancel",headers=h).status_code==404
        assert client.post(f"/v1/jobs/{future}/cancel").json()["status"]=="cancelled"
        assert client.get(f"/v1/jobs/{future}").json()["attempts"]==0
        sid = client.post("/v1/job-schedules",json={"prompt":"test","interval_seconds":60,
                          "run_at":int(time.time())-300}).json()["id"]
        end = time.monotonic()+10
        while time.monotonic()<end:
            runs = [r for r in client.get("/v1/jobs").json() if r["id"] != future]
            if runs:
                break
            time.sleep(.1)
        assert len(runs)==1
        item = wait(client,runs[0]["id"],"succeeded")
        assert item["schedule_id"]==sid and item["result"]["reply"]=="ok"
        assert client.get("/v1/job-schedules").json()[0]["next_run"]>int(time.time())
        assert client.post(f"/v1/job-schedules/{sid}/stop").json()=={"enabled":False}


def test_worker_claim_expiry_completion_and_actual_worker(setup):
    config, factory, worker = setup
    with factory(lambda _: reply("unused")) as client:
        jid = submit(client,kind="text_stats")
        assert client.post("/internal/worker/claim").status_code==401
        first = client.post("/internal/worker/claim",headers=worker).json()
        assert first["id"]==jid
        assert client.post("/internal/worker/claim",headers=worker).status_code==204
        with sqlite3.connect(config.database) as db:
            db.execute("UPDATE jobs SET lease_until=0 WHERE id=?",(jid,))
        second = client.post("/internal/worker/claim",headers=worker).json()
        counts = {"words":2,"characters":11,"lines":1}
        url = f"/internal/worker/{jid}/complete"
        assert client.post(url,headers=worker,json={"lease":first["lease"],"result":counts}).status_code==409
        for _ in range(2):
            assert client.post(url,headers=worker,json={"lease":second["lease"],"result":counts}).is_success
        assert client.get("/v1/jobs/"+jid).json()["result"]==counts
        other = submit(client,kind="text_stats",prompt="one\ntwo three")
        async def process():
            async with httpx.AsyncClient(base_url="http://test",headers=worker,
                                         transport=httpx.ASGITransport(app=client.app)) as connection:
                assert await once(connection)
        client.portal.call(process)
        assert client.get("/v1/jobs/"+other).json()["result"]=={"words":3,"characters":13,"lines":2}


def test_file_approval_survives_restart(setup):
    _, factory, _ = setup
    def model(req):
        history = json.loads(req.content)["messages"]
        if history[-1]["role"]=="tool":
            assert "applied" in history[-1]["content"]
            return reply("File saved")
        return call_tool("file_write",{"name":"notes.txt","content":"approved"})
    with factory(model) as c:
        jid = submit(c,use_tools=True)
        item = wait(c,jid,"waiting_approval")
        proposal, = item["write_proposals"]
        assert item["calls"]==1
    with factory(model) as c:
        c.post(f"/v1/write-proposals/{proposal['id']}/decision",json={"approve":True,"confirm":True}).raise_for_status()
        item = wait(c,jid,"succeeded")
        assert item["result"]["reply"]=="File saved"
        assert item["attempts"]==2 and item["calls"]==1 and len(item["write_proposals"])==1


def test_cancel_waiting_job_closes_proposals(setup):
    _, factory, _ = setup
    with factory(lambda _:call_tool("file_write",{"name":"a.txt","content":"a"})) as c:
        jid = submit(c,use_tools=True)
        pid = wait(c,jid,"waiting_approval")["write_proposals"][0]["id"]
        c.post(f"/v1/jobs/{jid}/cancel").raise_for_status()
        assert c.get("/v1/write-proposals/"+pid).json()["status"]=="declined"
        assert c.post(f"/v1/write-proposals/{pid}/decision",json={"confirm":True,"approve":True}).status_code==409


def test_interrupted_running_job_resumes_from_saved_tool_result(setup):
    _, factory, _ = setup
    import threading
    seen = threading.Event()
    settings = "/v1/agent-settings?scope=installation"
    baseline = {"confirm": True, "tone": None, "instructions": None}
    async def before(req):
        if json.loads(req.content)["messages"][-1]["role"]=="tool":
            seen.set()
            await asyncio.sleep(60)
        return call_tool("utc_now",{})
    with factory(before) as c:
        c.put(settings, json={**baseline, "name": "Compass"}).raise_for_status()
        jid = submit(c,use_tools=True)
        assert seen.wait(10)
        c.put(settings, json={**baseline, "name": "Renamed"}).raise_for_status()
    def after(req):
        messages = json.loads(req.content)["messages"]
        assert messages[0]["role"] == "system"
        assert "- **Name:** Compass" in messages[0]["content"]
        assert "Renamed" not in messages[0]["content"]
        assert sum(message["role"] == "system" for message in messages) == 1
        last = messages[-1]
        assert last["role"]=="tool" and last["tool_call_id"]=="x"
        return reply("recovered")
    with factory(after) as c:
        item = wait(c,jid,"succeeded")
        assert item["calls"]==1 and item["attempts"]==2


def test_budget_and_opt_in_delivery(setup):
    config,factory,_ = setup
    with factory(lambda req:call_tool("utc_now",{}),job_turns=1) as c:
        jid = submit(c,use_tools=True)
        assert wait(c,jid,"failed")["error"]=="ExecutionLimit"
        assert c.post("/v1/jobs",json={"prompt":"hi","notify_discord":True}).status_code==422
        with sqlite3.connect(config.database) as db:
            db.execute("UPDATE users SET discord_id='123' WHERE id='owner'")
            db.execute("UPDATE jobs SET spec=json_set(spec,'$.notify_discord',1) WHERE id=?",(jid,))
        bot = AsyncMock()
        bot.is_ready = Mock(return_value=True)
        c.app.state.discord_bot = bot
        recipient = AsyncMock()

        async def revoke_during_lookup(_):
            await c.app.state.db.execute("UPDATE users SET discord_id=NULL WHERE id='owner'")
            return recipient

        bot.fetch_user.side_effect = revoke_during_lookup
        c.portal.call(c.app.state.jobs.notify)
        recipient.send.assert_not_awaited()
        bot.fetch_user.reset_mock(side_effect=True)
        with sqlite3.connect(config.database) as db:
            db.execute("UPDATE users SET discord_id='123' WHERE id='owner'")
        c.portal.call(c.app.state.jobs.notify)
        bot.fetch_user.assert_awaited_once_with(123)
        bot.fetch_user.return_value.send.assert_awaited_once()
        c.portal.call(c.app.state.jobs.notify)
        bot.fetch_user.assert_awaited_once()


def test_running_cancel_interrupts_inference(setup):
    import threading
    _, factory, _ = setup
    started = threading.Event()
    interrupted = threading.Event()
    async def slow(req):
        started.set()
        try:
            await asyncio.sleep(60)
        finally:
            interrupted.set()
        return reply("late")
    with factory(slow) as client:
        jid = submit(client)
        assert started.wait(10)
        client.post(f"/v1/jobs/{jid}/cancel").raise_for_status()
        assert interrupted.wait(5)
        assert client.get(f"/v1/jobs/{jid}").json()["result"] is None


def test_revoked_member_cannot_publish_or_retrieve_worker_result(setup):
    _, factory, worker = setup
    with factory(lambda _:reply("unused")) as c:
        member = c.post("/v1/users",json={"name":"Member","confirm":True}).json()
        headers = {"Authorization":"Bearer "+member["token"]}
        pid = c.post("/v1/projects",json={"name":"Workspace","confirm":True}).json()["id"]
        membership = f"/v1/projects/{pid}/members/{member['id']}"
        c.put(membership,json={"enabled":True,"confirm":True}).raise_for_status()
        jid = c.post("/v1/jobs",headers=headers,json={"kind":"text_stats","prompt":"private","project_id":pid}).json()["id"]
        claim = c.post("/internal/worker/claim",headers=worker).json()
        c.put(membership,json={"enabled":False,"confirm":True}).raise_for_status()
        result = {"lease":claim["lease"],"result":{"characters":7,"words":1,"lines":1}}
        assert c.post(f"/internal/worker/{jid}/complete",headers=worker,json=result).status_code==409
        assert c.get(f"/v1/jobs/{jid}",headers=headers).status_code==404
        assert c.get("/v1/jobs",headers=headers).json()==[]


def test_restricted_proposal_after_restart(setup):
    _, factory, _ = setup
    def model(req):
        return call_tool("file_write", {"name": "restricted.txt", "content": "fixture"})
    with factory(model) as c:
        jid = submit(c, use_tools=True)
        proposal, = wait(c, jid, "waiting_approval")["write_proposals"]
        c.put("/v1/agent-settings/tools/files.propose?scope=personal",
              json={"restricted": True, "confirm": True}).raise_for_status()
    with factory(model) as c:
        decision = f"/v1/write-proposals/{proposal['id']}/decision"
        assert c.post(decision, json={"confirm": True, "approve": True}).status_code == 403
        assert c.get("/v1/workspace/restricted.txt").status_code == 404
        c.post(decision, json={"confirm": True, "approve": False}).raise_for_status()


def test_lowered_budget_blocks_waiting_job_after_restart(setup):
    _, factory, _ = setup
    def model(req):
        assert json.loads(req.content)["messages"][-1]["role"] == "user"
        return call_tool("file_write", {"name": "budget.txt", "content": "fixture"})

    with factory(model) as c:
        jid = submit(c, use_tools=True)
        proposal, = wait(c, jid, "waiting_approval")["write_proposals"]
        c.put("/v1/agent-settings/limits?scope=personal",
              json={"turns": None, "calls": 0, "confirm": True}).raise_for_status()
    with factory(model) as c:
        decision = f"/v1/write-proposals/{proposal['id']}/decision"
        assert c.post(decision, json={"confirm": True, "approve": True}).status_code == 409
        c.post(decision, json={"confirm": True, "approve": False}).raise_for_status()
        result = wait(c, jid, "failed")
        assert result["error"] == "ExecutionLimit"
        assert result["turns"] == 1 and result["calls"] == 1
        assert c.get("/v1/workspace/budget.txt").status_code == 404
