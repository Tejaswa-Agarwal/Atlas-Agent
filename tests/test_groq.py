import json
import time
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import DEFAULTS, GROQ_ROUTE, Settings, ProviderConfig, parse_custom_routes
from app.main import create_app

KEY = "groq-fixture"
AUTH = {"Authorization": "Bearer owner-fixture"}
PATH = "/v1/provider-setup/groq"


def test_groq_requires_explicit_environment_flag(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for value, expected in (("0", False), ("1", True)):
        monkeypatch.setenv("ATLAS_GROQ_FREE_PLAN", value)
        assert ("groq" in Settings.load().credential_routes) == expected
    monkeypatch.setenv("ATLAS_GROQ_FREE_PLAN", "yes")
    with pytest.raises(ValueError, match="ATLAS_GROQ_FREE_PLAN"):
        Settings.load()
    with pytest.raises(ValueError, match="ATLAS_CUSTOM_FREE_ROUTES"):
        parse_custom_routes(json.dumps({"custom-groq": {"base_url": GROQ_ROUTE[0], "model": GROQ_ROUTE[1]}}))


def test_groq_routes_streams_and_falls_back_with_isolated_credentials(tmp_path):
    base, model = GROQ_ROUTE
    fallback = ProviderConfig("openrouter", *DEFAULTS["openrouter"], SecretStr("openrouter-fixture"))
    settings = Settings(SecretStr("owner-fixture"), tmp_path / "atlas.sqlite3", (fallback,), groq_free_plan=True)
    groq_requests = []
    sampling_requests = []

    def transport(request):
        if request.url.host == "openrouter.ai":
            assert request.headers["authorization"] == "Bearer openrouter-fixture"
            body = json.loads(request.content)
            assert "temperature" not in body and "top_p" not in body
            return httpx.Response(200, json={"choices": [{"message": {"content": "Fallback"}}]})
        assert request.url.host == "api.groq.com"
        assert not request.url.query
        assert request.headers["authorization"] == "Bearer " + KEY
        if request.method == "GET":
            assert request.url.path == "/openai/v1/models"
            return httpx.Response(200, json={"data": [{"id": model}, {"id": "other-model"}]})
        assert request.url.path == "/openai/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == model
        assert body["max_completion_tokens"] == 1024 and "max_tokens" not in body
        prompt = body["messages"][-1]["content"]
        groq_requests.append(prompt)
        sampling_requests.append({key: body[key] for key in ("temperature", "top_p") if key in body})
        if prompt == "rate limited":
            return httpx.Response(429, headers={"Retry-After": "25"})
        if prompt == "redirect":
            return httpx.Response(302, headers={"Location": "https://elsewhere.invalid"})
        if body["stream"]:
            frame = {"choices": [{"finish_reason": "stop", "delta": {"content": "Groq SSE"}}]}
            return httpx.Response(200, content=("data: " + json.dumps(frame) + "\n\ndata: [DONE]\n\n").encode())
        return httpx.Response(200, json={"choices": [{"message": {"content": "Groq test"}}]})

    def open_app(approved=True):
        cfg = replace(settings, groq_free_plan=approved)
        return TestClient(create_app(cfg, httpx.MockTransport(transport)), headers=AUTH)

    data = {"base_url": base, "model": model, "key": KEY, "enabled": True, "confirm": True}
    sampling = "/v1/admin/provider-sampling/groq"
    tuning = {"model": model, "confirm": True, "temperature": 0, "top_p": 0.72}
    with open_app(False) as c:
        assert c.put(PATH, json=data).status_code == 422
    with open_app() as c:
        assert c.put(PATH, json={**data, "base_url": "https://elsewhere.invalid"}).status_code == 422
        assert c.put(PATH, json={**data, "key": "openrouter-fixture"}).status_code == 422
        assert c.put(PATH, json={**data, "model": "other-model"}).status_code == 422
        c.put(PATH, json=data).raise_for_status()
        assert c.get(PATH + "/models").json() == {"models": [model]}
        assert c.post(PATH + "/test").json() == {"ok": True, "model": model}
        assert sampling_requests[-1] == {}
        member = c.post("/v1/users", json={"name": "Member", "confirm": True}).raise_for_status().json()
        assert c.put(sampling, json=tuning, headers={"Authorization": "Bearer " + member["token"]}).status_code == 403
        assert c.put(sampling, json={**tuning, "model": "stale-model"}).status_code == 409
        assert c.put(sampling, json={**tuning, "top_p": 0}).status_code == 422
        assert c.put(sampling, json={**tuning, "temperature": 2.5}).status_code == 422
        unsupported = "/v1/admin/provider-sampling/openrouter"
        assert c.put(unsupported, json={**tuning, "model": DEFAULTS["openrouter"][1]}).status_code == 422
        c.put(sampling, json=tuning).raise_for_status()
        c.post(PATH + "/test").raise_for_status()
        assert sampling_requests[-1] == {"temperature": 0, "top_p": 0.72}
        assert KEY not in c.get("/v1/provider-setup").text
        thread = c.post("/v1/conversations", json={"name": "Groq"}).json()["id"]
        c.put(f"/v1/conversations/{thread}/routes", json={"provider": "groq", "model": model}).raise_for_status()
        run = c.post("/v1/runs", json={"conversation_id": thread, "prompt": "stream"}).raise_for_status().json()["id"]
        for _ in range(120):
            result = c.get("/v1/runs/" + run).json()
            if result["status"] != "running":
                break
            time.sleep(.025)
        assert result["status"] == "completed"
        assert [event["value"] for event in result["events"] if event["kind"] == "text"] == ["Groq SSE"]
        c.put("/v1/admin/routing", json={"confirm": True, "providers": [
            {"name": "groq", "max_tokens": 1024}, {"name": "openrouter", "max_tokens": 1024},
        ]}).raise_for_status()
        for prompt in ("rate limited", "redirect"):
            c.put(PATH, json=data).raise_for_status()  # Clear cooldown between independent failure cases.
            result = c.post("/v1/chat", json={"messages": [{"role": "user", "content": prompt}]}).raise_for_status().json()
            assert result["provider"] == "openrouter"
            if prompt == "rate limited":
                limit = next(item for item in c.get("/v1/admin/provider-limits").json() if item["name"] == "groq")
                assert limit["limited_model"] == model and limit["retry_after_seconds"] > 0
        assert groq_requests[-3:] == ["stream", "rate limited", "redirect"]
        assert sampling_requests[-3:] == [{"temperature": 0, "top_p": 0.72}] * 3
    with open_app(False) as c:
        assert c.post(PATH + "/test").status_code == 404
        assert all(item["name"] != "groq" for item in c.get("/v1/admin/overview").json()["providers"])
    with open_app() as c:
        assert c.post(PATH + "/test").is_success
        assert sampling_requests[-1] == {"temperature": 0, "top_p": 0.72}
        c.put(sampling, json={**tuning, "temperature": None, "top_p": None}).raise_for_status()
        c.post(PATH + "/test").raise_for_status()
        assert sampling_requests[-1] == {}
        c.request("DELETE", PATH, json={"confirm": True}).raise_for_status()
        assert c.post(PATH + "/test").status_code == 422
