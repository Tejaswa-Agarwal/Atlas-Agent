import asyncio
import json
import sqlite3
import threading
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
    data = wait(client, f"/v1/runs/{rid}/task", lambda item: condition(item["task"]), headers=auth)
    return data["task"]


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
