import asyncio
import json
import sqlite3
import threading
import time
from dataclasses import replace
from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ProviderConfig, Settings
from app.main import create_app
from test_chat_runs import wait

TOKEN = SecretStr("durable-task-test")
LIMITS = "/v1/agent-settings/controller-limits"


@pytest.fixture
def controller(tmp_path):
    cfg = Settings(TOKEN, tmp_path / "atlas.db", (ProviderConfig("primary", "https://primary.test", "model1", TOKEN),))

    def start(handler, **overrides):
        return TestClient(create_app(replace(cfg, **overrides), httpx.MockTransport(handler)),
                          headers={"Authorization": "Bearer " + TOKEN.get_secret_value()})

    return cfg, start


def frame(content=None, tool=None, arguments=None, finish="stop"):
    delta = {"content": content} if content else {}
    if tool:
        finish = "tool_calls"
        delta = {"tool_calls": [{"index": 0, "id": tool + str((arguments or {}).get("number", "")),
                                  "function": {"name": tool, "arguments": json.dumps(arguments)}}]}
    record = {"choices": [{"delta": delta, "finish_reason": finish}]}
    return httpx.Response(200, text=f"data: {json.dumps(record)}\n\n")


def begin(client, prompt, *, cid=None, project=None, auth=None, mode="background", tools=False, file_id=None, route=None):
    if cid is None:
        cid = client.post("/v1/conversations", headers=auth, json={"name": "Durable chat", "project_id": project}).raise_for_status().json()["id"]
    data = {"conversation_id": cid, "project_id": project, "prompt": prompt, "execution": mode, "use_tools": tools,
            "file_id": file_id, "route": route, "wait_for_approval": True}
    run = client.post("/v1/runs", headers=auth, json=data).raise_for_status().json()
    assert run["background"]
    return cid, run["id"]


def observe(client, rid, condition, *, auth=None):
    expires = time.monotonic() + 8
    while time.monotonic() < expires:
        task = client.get(f"/v1/runs/{rid}/task", headers=auth).raise_for_status().json()["task"]
        if condition(task):
            return task
        time.sleep(.04)
    pytest.fail(str(task))


def test_ten_page_document_recovers_after_restart(controller):
    config, start = controller
    pypdf = pytest.importorskip("pypdf")
    pytest.importorskip("reportlab")
    interrupted = threading.Event()

    def reply(request):
        body = json.loads(request.content)
        history = body["messages"]
        assert body["model"] == "model1"
        available = {entry["function"]["name"] for entry in body["tools"]}
        assert "file_write" not in available and "save_document_section" in available
        completed = sum(1 for entry in history if entry["role"] == "tool")
        if completed < 10:
            number = completed + 1
            text = f"Chapter {number} marker\n" + ("The night ferry carried a map to the old harbor. " * 48)
            return frame(tool="save_document_section", arguments={"number": number, "text": text})
        if completed == 10:
            return frame(tool="export_task_document", arguments={"title": "Ferry Story", "formats": ["pdf", "docx"]})
        return frame("The story files are ready.")

    async def first(request):
        if sum(m["role"] == "tool" for m in json.loads(request.content)["messages"]) == 3:
            interrupted.set()
            await asyncio.sleep(60)
        return reply(request)

    with start(first) as client:
        cid, rid = begin(client, "Write a 10-page story in PDF and DOCX", mode="auto")
        assert interrupted.wait(5)
        draft_url = f"/v1/runs/{rid}/task/draft"
        draft = client.get(draft_url).raise_for_status().text
        assert "Chapter 3 marker" in draft and "Chapter 4 marker" not in draft
        member = client.post("/v1/users",json={"name":"Draft isolation","confirm":True}).json()
        assert client.get(draft_url,headers={"Authorization":"Bearer " + member["token"]}).status_code == 404
    with start(reply) as client:
        result = observe(client, rid, lambda task: task["status"] in {"failed", "succeeded"})
        assert result["status"] == "succeeded", result
        assert result["turns"] == 13 and result["calls"] == 11 and result["sections"] == 10
        assert result["model"] == "primary / model1"
        history = client.get("/v1/session", params={"conversation_id": cid, "include_ids": True}).json()
        assert len(history) == 1
        files = {item["name"]: client.get(f"/v1/runs/{rid}/artifacts/{item['id']}").content for item in history[0]["artifacts"]}
        pdf = pypdf.PdfReader(BytesIO(files["Ferry Story.pdf"]))
        assert len(pdf.pages) == 10
        with ZipFile(BytesIO(files["Ferry Story.docx"])) as word:
            xml = word.read("word/document.xml").decode()
            for number, page in enumerate(pdf.pages, 1):
                marker = f"Chapter {number} marker"
                assert marker in page.extract_text()
                assert xml.count(marker) == 1
            assert xml.count('w:type="page"') == 9
    with sqlite3.connect(config.database) as db:
        assert db.execute("SELECT count(*) FROM session_turns WHERE conversation_id=?", (cid,)).fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM job_tool_calls WHERE job_id=?", (rid,)).fetchone() == (11,)


def test_approval_waits_without_deadline_across_restart_and_fallback(controller):
    config, start = controller
    fallback = ProviderConfig("fallback", "https://fallback.test", "model2", TOKEN)

    def before(request):
        return frame(tool="file_write", arguments={"name": "notes.md", "content": "Approved once"})

    with start(before) as client:
        cid, rid = begin(client, "Create a reviewed file", tools=True)
        pending = observe(client, rid, lambda task: task["status"] == "waiting_approval")
        assert pending["deadline"] is None and pending["active_remaining"] > 0
        other = client.post("/v1/users", json={"name": "Other account", "confirm": True}).json()
        other_auth = {"Authorization": "Bearer " + other["token"]}
        request_id = client.get("/v1/write-proposals", params={"request_id": rid}).json()[0]["id"]
        path = f"/v1/write-proposals/{request_id}/decision"
        assert client.get(f"/v1/runs/{rid}/task", headers=other_auth).status_code == 404

    def after(request):
        history = json.loads(request.content)["messages"]
        assert json.loads(history[-1]["content"])["result"] == "File review: applied"
        if request.url.host == "primary.test":
            return frame("Interrupted fragment", finish=None)
        return frame("File approved and saved.")

    with start(after, providers=config.providers + (fallback,)) as client:
        assert client.post(path, headers=other_auth, json={"approve": True, "confirm": True}).status_code == 404
        for _ in range(2):
            assert client.post(path, json={"approve": True, "confirm": True}).json()["status"] == "applied"
        result = observe(client, rid, lambda task: task["status"] == "succeeded")
        assert result["model"] == "fallback / model2"
        assert result["calls"] == 1
        events = client.get(f"/v1/runs/{rid}").json()["events"]
        assert any(event["value"] == "interrupted" for event in events if event["kind"] == "attempt_failed")
        assert client.get("/v1/workspace/notes.md").json()["content"] == "Approved once"
        assert len(client.get("/v1/session", params={"conversation_id": cid}).json()) == 1


def test_pause_resume_preserves_attachment_and_selected_route(controller):
    _, start = controller
    attempted = threading.Event()

    async def stall(request):
        assert "Context marker" in json.loads(request.content)["messages"][-1]["content"]
        attempted.set()
        await asyncio.sleep(60)

    with start(stall) as client:
        cid = client.post("/v1/conversations", json={"name": "Pause with file"}).json()["id"]
        fid = client.post(f"/v1/conversations/{cid}/files?name=notes.txt", content=b"Context marker").json()["id"]
        _, rid = begin(client, "Read these notes", cid=cid, file_id=fid, route={"provider": "primary", "model": "model1"})
        assert attempted.wait(5)
        client.post(f"/v1/runs/{rid}/task/pause").raise_for_status()
        assert observe(client, rid, lambda task: task["paused"])["turns"] == 1

    def resumed(request):
        data = json.loads(request.content)
        assert data["model"] == "model1" and "Context marker" in data["messages"][-1]["content"]
        return frame("Notes read.")

    with start(resumed) as client:
        assert observe(client, rid, lambda task: task["paused"])["status"] == "queued"
        client.post(f"/v1/runs/{rid}/task/resume").raise_for_status()
        assert observe(client, rid, lambda task: task["status"] == "succeeded")["turns"] == 2


def test_rate_limit_and_truncation_are_observable(controller):
    _, start = controller
    attempts = []

    def handler(_):
        attempts.append(1)
        return httpx.Response(429, headers={"Retry-After": "2"}) if len(attempts) == 1 else frame("Partial answer",finish="length")

    with start(handler) as client:
        client.app.state.router.cooldown_seconds = 1
        cid, rid = begin(client, "Prepare a long response")
        waiting = observe(client, rid, lambda task: task["progress"] == "Rate limited")
        assert waiting["active_remaining"] > 0 and waiting["deadline"] is None
        terminal = observe(client, rid, lambda task: task["status"] == "failed")
        assert terminal["error"] == "Provider output truncated" and terminal["partial"]
        assert terminal["model"] == "primary / model1" and len(attempts) == 2
        assert client.get("/v1/session", params={"conversation_id": cid}).json() == []


def test_owner_limits_and_project_revocation(controller):
    _, start = controller

    with start(lambda _: frame(tool="utc_now", arguments={})) as client:
        policy = client.get(LIMITS).json()
        policy.update(background_turns=1, background_calls=1, output_tokens=800)
        client.put(LIMITS, json={"policy": policy, "confirm": True}).raise_for_status()
        owner = client.post("/v1/users", json={"name": "member", "confirm": True}).json()
        auth = {"Authorization": "Bearer " + owner["token"]}
        assert client.put(LIMITS, headers=auth, json={"policy": policy, "confirm": True}).status_code == 403
        _, rid = begin(client, "Calculate now", tools=True)
        assert observe(client, rid, lambda task: task["status"] == "failed")["error"] == "Model turn budget exhausted"
        project = client.post("/v1/projects", json={"name":"Shared", "confirm":True}).json()["id"]
        membership = f"/v1/projects/{project}/members/{owner['id']}"
        client.put(membership, json={"enabled":True,"confirm":True}).raise_for_status()
        cid, rid = begin(client, "Work in this project", project=project, auth=auth)
        client.post(f"/v1/runs/{rid}/task/pause", headers=auth).raise_for_status()
        client.put(membership, json={"enabled":False,"confirm":True}).raise_for_status()
        assert client.get(f"/v1/runs/{rid}/task", headers=auth).status_code == 404
        assert client.post(f"/v1/runs/{rid}/task/resume",headers=auth).status_code == 404

    with start(lambda _: frame("Other")) as client:
        assert client.get(LIMITS).json() == policy
        assert observe(client,rid,lambda task: task["status"] == "failed")["error"] == "Access revoked"
        assert client.get("/v1/session",params={"conversation_id":cid,"project_id":project}).json() == []


def test_auto_promotes_before_first_large_tool_batch(controller):
    _, start = controller
    requests = []

    def upstream(request):
        messages = json.loads(request.content)["messages"]
        requests.append(messages)
        if messages[-1]["role"] == "tool":
            assert len([item for item in messages if item["role"] == "tool"]) == 3
            return frame("The three calculations are complete.")
        calls = [{"index": index, "id": f"date-{index}", "function": {"name": "offset_date",
                  "arguments": json.dumps({"start":"2026-01-01","days":index})}} for index in range(3)]
        packet = {"choices":[{"delta":{"tool_calls":calls},"finish_reason":"tool_calls"}]}
        return httpx.Response(200, text=f"data: {json.dumps(packet)}\n\n")

    with start(upstream) as client:
        cid = client.post("/v1/conversations",json={"name":"Check dates"}).json()["id"]
        rid = client.post("/v1/runs",json={"conversation_id":cid,"prompt":"Calculate three dates",
                                          "execution":"auto","use_tools":True}).raise_for_status().json()["id"]
        wait(client,f"/v1/runs/{rid}/task",lambda result: result["task"] is not None)
        result = observe(client,rid,lambda task: task["status"] == "succeeded")
        assert result["calls"] == 3 and result["turns"] == 2
        assert len(requests) == 2
        events = client.get(f"/v1/runs/{rid}").json()["events"]
        assert [item["kind"] for item in events[:2]] == ["attempt","background"]


def test_saved_artifact_source_resumes_and_clears_with_chat(controller):
    config, start = controller
    interrupted = threading.Event()

    async def first(request):
        history = json.loads(request.content)["messages"]
        if history[-1]["role"] == "tool":
            interrupted.set()
            await asyncio.sleep(60)
        return frame(tool="create_chat_file", arguments={"name":"notes.txt","content":"Durable source"})

    with start(first) as client:
        cid, rid = begin(client,"Create a text file",tools=True)
        assert interrupted.wait(5)
    def second(request):
        assert len([item for item in json.loads(request.content)["messages"] if item["role"] == "tool"]) == 1
        return frame("The file is ready.")
    with start(second) as client:
        assert observe(client,rid,lambda task: task["status"] == "succeeded")["calls"] == 1
        history = client.get("/v1/session",params={"conversation_id":cid,"include_ids":True}).json()
        fid = history[0]["artifacts"][0]["id"]
        file = f"/v1/runs/{rid}/artifacts/{fid}"
        assert client.get(file).content == b"Durable source"
        client.post("/v1/conversations/clear-history",params={"conversation_id":cid},json={"confirm":True}).raise_for_status()
        assert client.get(file).status_code == 404
        assert client.get(f"/v1/jobs/{rid}").status_code == 404
    with sqlite3.connect(config.database) as db:
        assert db.execute("SELECT count(*) FROM job_artifact_sources WHERE job_id=?", (rid,)).fetchone() == (0,)


def test_controller_concurrency_and_scoped_cancellation(controller):
    _, start = controller
    in_flight = threading.Event()

    async def pause_provider(_):
        in_flight.set()
        await asyncio.sleep(60)

    with start(pause_provider) as client:
        policy = client.get(LIMITS).json()
        client.put(LIMITS,json={"confirm":True,"policy":{**policy,"concurrency":1}}).raise_for_status()
        _, rid = begin(client,"Occupy the controller")
        assert in_flight.wait(5)
        assert client.post("/v1/chat",json={"messages":[{"role":"user","content":"Another chat"}]}).status_code == 409
        assert client.post("/v1/runs",json={"prompt":"Another browser chat"}).status_code == 409
        member = client.post("/v1/users",json={"name":"Other person","confirm":True}).json()
        auth = {"Authorization":"Bearer "+member["token"]}
        assert client.delete(f"/v1/runs/{rid}",headers=auth).status_code == 404
        client.delete(f"/v1/runs/{rid}").raise_for_status()
        assert observe(client,rid,lambda task: task["status"] == "cancelled")["turns"] == 1


def test_new_personal_file_needs_no_approval_in_background(controller):
    _, start = controller

    def upstream(request):
        history = json.loads(request.content)["messages"]
        if history[-1]["role"] == "tool":
            assert "personal workspace" in history[-1]["content"]
            return frame("The personal note was saved.")
        return frame(tool="file_create", arguments={"name":"personal.md","content":"Private note"})

    with start(upstream) as client:
        _, rid = begin(client,"Save a new personal note",tools=True)
        status = observe(client,rid,lambda task: task["status"] == "succeeded")
        assert status["calls"] == 1
        assert client.get("/v1/write-proposals",params={"request_id":rid}).json() == []
        assert client.get("/v1/workspace/personal.md").json()["content"] == "Private note"


def test_manual_retry_uses_saved_tool_result(controller):
    _, start = controller
    final_attempts = []

    def upstream(request):
        history = json.loads(request.content)["messages"]
        if history[-1]["role"] != "tool":
            return frame(tool="utc_now", arguments={})
        final_attempts.append(history[-1]["content"])
        if len(final_attempts) == 1:
            return frame("Incomplete response", finish="length")
        return frame("Recovered response.")

    with start(upstream) as client:
        cid, rid = begin(client, "Get the current time", tools=True)
        result = observe(client, rid, lambda task: task["status"] == "failed")
        assert result["can_retry"] and result["calls"] == 1
        client.post(f"/v1/runs/{rid}/task/retry").raise_for_status()
        completed = observe(client, rid, lambda task: task["status"] == "succeeded")
        assert completed["turns"] == 3 and completed["calls"] == 1 and completed["retries"] == 1
        assert len(final_attempts) == 2 and final_attempts[0] == final_attempts[1]
        transcript = client.get("/v1/session", params={"conversation_id":cid}).json()
        assert [turn["reply"] for turn in transcript] == ["Recovered response."]


def test_protected_extension_approval_survives_restart_and_ambiguous_call_is_not_repeated(controller, monkeypatch):
    from app.tools.registry import NoArguments, Tool, TOOLS

    _, start = controller
    invoked = threading.Event()
    effects = []

    async def handler(_):
        effects.append("requested")
        invoked.set()
        await asyncio.sleep(60)

    monkeypatch.setitem(TOOLS, "protected_fixture", Tool(
        "protected_fixture", "Test fixture for reviewable effects.", NoArguments, "files.propose",
        handler, review=lambda _: "One test action", version="effect-v1",
    ))

    def upstream(request):
        history = json.loads(request.content)["messages"]
        if history[-1]["role"] == "tool":
            assert "prior tool outcome is unknown" in history[-1]["content"]
            return frame("The operation could not be confirmed.")
        return frame(tool="protected_fixture", arguments={})

    with start(upstream) as client:
        _, rid = begin(client, "Run a protected operation", tools=True)
        observe(client, rid, lambda task: task["status"] == "waiting_approval")
        proposal = client.get("/v1/write-proposals", params={"request_id": rid}).json()[0]
        assert proposal["kind"] == "tool" and not effects

    with start(upstream) as client:
        url = f"/v1/write-proposals/{proposal['id']}/decision"
        approval = {"approve": True, "confirm": True}
        client.post(url, json=approval).raise_for_status()
        client.post(url, json=approval).raise_for_status()
        assert invoked.wait(5)

    with start(upstream) as client:
        status = observe(client,rid,lambda task: task["status"] == "succeeded")
        assert status["progress"] == "Completed with warnings"
        assert effects == ["requested"] and status["calls"] == 1


def test_revoked_extension_result_never_reaches_provider_after_resume(controller, monkeypatch):
    from app.tools.registry import NoArguments, Tool, ToolFailure, TOOLS

    _, start = controller
    reached = threading.Event()
    granted = True

    async def guard(_):
        if not granted:
            raise ToolFailure("Grant revoked")

    async def handler(_):
        return "Scoped result"

    monkeypatch.setitem(TOOLS, "scoped_fixture", Tool(
        "scoped_fixture", "Read fixture data.", NoArguments, "files.read", handler, authorize=guard,
    ))

    async def before(request):
        if json.loads(request.content)["messages"][-1]["role"] == "tool":
            reached.set()
            await asyncio.sleep(60)
        return frame(tool="scoped_fixture", arguments={})

    with start(before) as client:
        _, rid = begin(client, "Read scoped fixture data", tools=True)
        assert reached.wait(5)
    granted = False

    def unexpected(_):
        pytest.fail("A revoked result reached the provider")

    with start(unexpected) as client:
        status = observe(client,rid,lambda task: task["status"] == "failed")
        assert status["error"] == "Tool access changed since the checkpoint."
