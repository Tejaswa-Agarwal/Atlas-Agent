import asyncio
import json
from dataclasses import replace
from uuid import UUID

from fastapi.testclient import TestClient
import httpx
from pydantic import SecretStr
import pytest

from app.config import AI_HORDE_BASE, DEFAULTS, ProviderConfig, Settings, parse_custom_routes
from app.main import create_app
from app.providers.ai_horde import AIHordeProvider
from test_chat_runs import wait

MODEL = "koboldcpp/Fixture-Chat"
ALTERNATE = "koboldcpp/Another"
KEY = "horde-fixture"
JOB = "00000000-0000-4000-8000-000000000001"
PATH = "/v1/provider-setup/aihorde"
EDIT = {"base_url": AI_HORDE_BASE, "model": MODEL, "key": KEY, "confirm": True, "enabled": True}


def finished(content="Completed by AI Horde", **fields):
    return httpx.Response(200, json={"done": True, "generations": [{
        "message": {"role": "assistant", "content": content, "reasoning_content": "private reasoning"},
        "finish_reason": "stop", **fields,
    }]})


def test_environment_pins_horde_endpoint(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ATLAS_AI_HORDE_MODEL", MODEL)
    assert Settings.load().credential_routes["aihorde"] == (AI_HORDE_BASE, MODEL)
    with pytest.raises(ValueError, match="ATLAS_CUSTOM_FREE_ROUTES"):
        parse_custom_routes(json.dumps({"custom-horde": {"base_url": AI_HORDE_BASE, "model": MODEL}}))
    monkeypatch.setenv("ATLAS_AI_HORDE_MODEL", "invalid model")
    with pytest.raises(ValueError, match="ATLAS_AI_HORDE_MODEL"):
        Settings.load()


def test_saved_horde_route_catalog_chat_and_fallback(tmp_path):
    key = SecretStr("owner-fixture")
    fallback = ProviderConfig("openrouter", *DEFAULTS["openrouter"], SecretStr("fallback-fixture"))
    settings = Settings(key, tmp_path / "atlas.sqlite3", (fallback,), ai_horde_model=MODEL)

    def handler(request):
        if request.url.host == "openrouter.ai":
            assert request.headers["authorization"] == "Bearer fallback-fixture"
            assert "apikey" not in request.headers
            return httpx.Response(200, json={"choices": [{"message": {"content": "Fallback"}}]})
        assert request.url.host == "aihorde.net"
        assert request.headers["client-agent"].startswith("Atlas:")
        assert "authorization" not in request.headers
        if request.url.path.endswith("/status/models"):
            assert "apikey" not in request.headers
            assert request.url.params == httpx.QueryParams({"type": "text", "chat": "true"})
            return httpx.Response(200, json=[
                {"name": MODEL, "jobs": 3.0, "queued": 1024, "eta": 42,
                 "chat": {"workers": 2, "features": ["tools"]}},
                {"name": "offline", "count": 5, "chat": {"workers": 0}},
                {"name": "malformed", "chat": {"workers": True}},
            ])
        if request.method == "POST":
            assert request.headers["apikey"] == KEY
            body = json.loads(request.content)
            assert body["model"] in {MODEL, ALTERNATE} and body["max_tokens"] == 1024
            assert body["horde"]["context_fit"] == "reject"
            UUID(body["horde"]["operation_key"])
            if body["messages"][-1]["content"] == "Unavailable":
                return httpx.Response(403, json={"rc": "NoEligibleWorker", "message": "Upstream details"})
            return httpx.Response(202, json={"id": JOB})
        assert "apikey" not in request.headers
        assert request.method == "GET" and request.url.path.endswith(JOB)
        return finished()

    def app(config=settings):
        return TestClient(create_app(config, httpx.MockTransport(handler)),
                          headers={"Authorization": "Bearer " + key.get_secret_value()})

    unpinned = replace(settings, ai_horde_model=None)
    with app(unpinned) as client:
        route = next(p for p in client.get("/v1/provider-setup").json() if p["name"] == "aihorde")
        assert route["model"] == "" and not route["has_key"] and not route["model_locked"]
        assert client.get(PATH + "/models").json() == {"models": [MODEL]}
        member = client.post("/v1/users", json={"name":"Browser member","confirm":True}).raise_for_status().json()
        assert client.put(PATH, json=EDIT, headers={"Authorization":"Bearer " + member["token"]}).status_code == 403
        assert client.put(PATH, json={**EDIT, "model":"bad model"}).status_code == 422
        client.put(PATH, json=EDIT).raise_for_status()
        client.put(PATH, json={**EDIT, "model": ALTERNATE, "key": None}).raise_for_status()
    with app(unpinned) as client:
        assert client.post(PATH + "/test").json() == {"ok": True, "model": ALTERNATE}
    with app() as client:
        route = next(p for p in client.get("/v1/provider-setup").json() if p["name"] == "aihorde")
        assert route["model_locked"]
        assert client.put(PATH, json={**EDIT, "base_url": "https://elsewhere.invalid"}).status_code == 422
        assert client.put(PATH, json={**EDIT, "model": "other"}).status_code == 422
        assert client.put(PATH, json={**EDIT, "key":"fallback-fixture"}).status_code == 422
        client.put(PATH, json=EDIT).raise_for_status()
        assert KEY not in client.get("/v1/provider-setup").text
        assert client.get(PATH + "/models?include_capabilities=true").json() == {
            "models": [MODEL], "capabilities": {MODEL: {"images": False, "streaming": False, "tools": True}},
            "availability": {MODEL: {"workers": 2, "queued_jobs": 3, "eta_seconds": 42}},
        }
        assert client.post(PATH + "/test").json() == {"ok": True, "model": MODEL}
        thread = client.post("/v1/conversations", json={"name": "Horde"}).raise_for_status().json()["id"]
        client.put(f"/v1/conversations/{thread}/routes", json={"provider": "aihorde", "model": MODEL}).raise_for_status()
        run = client.post("/v1/runs", json={"conversation_id": thread, "prompt": "Hello"}).raise_for_status().json()["id"]
        state = wait(client, "/v1/runs/" + run, lambda item: item["status"] == "completed")
        assert "private reasoning" not in str(state)
        assert client.get(f"/v1/session?conversation_id={thread}").json()[-1]["reply"] == "Completed by AI Horde"
        client.put("/v1/admin/routing", json={"confirm":True,"providers":[
            {"name":"aihorde","max_tokens":1024}, {"name":"openrouter","max_tokens":1024},
        ]}).raise_for_status()
        request = {"messages":[{"role":"user","content":"Unavailable"}]}
        assert client.post("/v1/chat", json=request).raise_for_status().json()["provider"] == "openrouter"
    with app() as client:
        assert client.post(PATH + "/test").json()["ok"]
        client.request("DELETE", PATH, json={"confirm": True}).raise_for_status()
        assert all(p["name"] != "aihorde" for p in client.get("/v1/admin/overview").json()["providers"])


def test_cancels_known_queue_job_without_forwarding_credentials():
    async def run():
        polled = asyncio.Event()
        cancelled = []

        def handler(request):
            if request.method == "POST":
                return httpx.Response(202, json={"id": JOB})
            assert "apikey" not in request.headers
            if request.method == "DELETE":
                cancelled.append(request.url.path)
                return httpx.Response(200, json={"done": False})
            polled.set()
            return httpx.Response(200, json={"done": False, "is_possible": True})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            route = AIHordeProvider(ProviderConfig("aihorde", AI_HORDE_BASE, MODEL, SecretStr(KEY)), client)
            work = asyncio.create_task(route.complete([{"role":"user","content":"Cancel"}], []))
            await asyncio.wait_for(polled.wait(), timeout=3)
            work.cancel()
            with pytest.raises(asyncio.CancelledError):
                await work
            assert cancelled == ["/api/v2/generate/chat/status/" + JOB]

    asyncio.run(run())


def test_horde_chat_waits_for_queue_and_displays_worker_failure(tmp_path, monkeypatch):
    monkeypatch.setattr("app.providers.ai_horde.POLL_SECONDS", 0.01)
    owner = SecretStr("fixture-owner")
    settings = Settings(owner, tmp_path / "queued.sqlite3", (), ai_horde_timeout_seconds=2)
    polls = 0
    submitted = []
    cancelled = []

    async def handler(request):
        nonlocal polls
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload["horde"]["availability_mode"] == "wait"
            assert payload["horde"]["trusted_workers"] and payload["horde"]["validated_backends"]
            submitted.append(payload["messages"][-1]["content"])
            return httpx.Response(202, json={"id": JOB})
        if request.method == "DELETE":
            assert len(submitted) == 3 and "apikey" not in request.headers
            cancelled.append(request.url.path)
            return httpx.Response(200, json={})
        assert request.method == "GET"
        polls += 1
        if len(submitted) == 3:
            return httpx.Response(200, json={"done": False, "is_possible": True})
        if len(submitted) == 2:
            return httpx.Response(200, json={"faulted": True, "fault_reason": "private upstream message"})
        if polls == 1:
            return httpx.Response(200, json={"done": False, "is_possible": False, "impossible_reason": None})
        if polls == 2:
            return httpx.Response(503)
        await asyncio.sleep(1.1)
        return finished()

    with TestClient(create_app(settings, httpx.MockTransport(handler)),
                    headers={"Authorization": "Bearer " + owner.get_secret_value()}) as client:
        client.put(PATH, json=EDIT).raise_for_status()
        client.put("/v1/admin/routing", json={"confirm": True,
            "providers": [{"name": "aihorde", "max_tokens": 1024}],
            "policy": {"timeout_seconds": 1, "retries": 2, "cooldown_seconds": 30},
        }).raise_for_status()
        for prompt, status in (("Wait for a worker", "completed"), ("Worker fails", "failed")):
            rid = client.post("/v1/runs", json={"prompt": prompt}).raise_for_status().json()["id"]
            wait(client, "/v1/runs/" + rid, lambda result: result["status"] == status)
        assert submitted == ["Wait for a worker", "Worker fails"]
        assert "worker failed" in client.get("/v1/runs").json()[0]["error"]
        assert "private upstream message" not in client.get("/v1/runs/" + rid).text
        rid = client.post("/v1/runs", json={"prompt": "Queue stalls"}).raise_for_status().json()["id"]
        wait(client, "/v1/runs/" + rid, lambda result: result["status"] == "failed")
        assert "timed out waiting for a reply" in client.get("/v1/runs").json()[0]["error"]
        assert submitted == ["Wait for a worker", "Worker fails", "Queue stalls"]
        assert cancelled == ["/api/v2/generate/chat/status/" + JOB]
