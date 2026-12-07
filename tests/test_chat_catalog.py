from dataclasses import replace
import json

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import AI_HORDE_BASE, DEFAULTS, GROQ_ROUTE, ProviderConfig, Settings
from app.main import create_app
from app.providers.ai_horde import AIHordeProvider
from app.providers.compatible import CompatibleProvider
from test_chat_runs import chunk, wait
from test_managed_agents import account, create, publish


PATH = "/v1/conversations/model-catalog"
FREE = "example/vision:free"
HORDE = "worker/default"
HORDE_ALTERNATE = "worker/alternate"
HORDE_JOB = "b95fe5b7-459f-49c4-8396-e03cefd13f29"


def test_live_chat_catalog_filters_and_routes_member_selections(tmp_path):
    owner = "fixture-owner-for-chat-catalog-only"
    settings = Settings(SecretStr(owner), tmp_path / "atlas.sqlite3", ())
    discovery = []
    submitted = []

    def respond(request):
        if request.url.path.endswith("/models"):
            discovery.append(request.url.host)
            if request.url.host == "aihorde.net":
                assert "apikey" not in request.headers
                return httpx.Response(200, json=[
                    {"name": HORDE, "jobs": 0.0, "eta": 0, "chat": {"workers": 1}},
                    {"name": HORDE_ALTERNATE, "jobs": 1.5, "eta": "-1", "chat": {"workers": 2}},
                    {"name": "worker/offline", "count": 3, "chat": {"workers": 0}},
                ])
            if request.url.host == "api.groq.com":
                return httpx.Response(503, json={"error": "private upstream error"})
            return httpx.Response(200, json={"data": [
                {"id": DEFAULTS["openrouter"][1]}, {"id": "example/paid"},
                {"id": FREE, "context_length": 32768, "architecture": {"input_modalities": ["text", "image"]}},
            ]})
        if request.url.path.endswith("/status/" + HORDE_JOB):
            return httpx.Response(200, json={"done": True, "generations": [{
                "finish_reason": "stop", "message": {"role": "assistant", "content": "horde reply"},
            }]})
        submitted.append(json.loads(request.content)["model"])
        if request.url.host == "aihorde.net":
            assert request.headers["apikey"] == "fixture-key"
            return httpx.Response(202, json={"id": HORDE_JOB})
        return httpx.Response(200, content=chunk("router reply", "stop"))

    app = create_app(settings, httpx.MockTransport(respond))
    with TestClient(app, headers={"Authorization": "Bearer " + owner}) as client:
        state = app.state
        key = SecretStr("fixture-key")
        state.router.providers = [
            CompatibleProvider(ProviderConfig("openrouter", *DEFAULTS["openrouter"], key), state.tool_client),
            AIHordeProvider(ProviderConfig("aihorde", AI_HORDE_BASE, HORDE, key), state.tool_client),
            CompatibleProvider(ProviderConfig("groq", *GROQ_ROUTE, key), state.tool_client),
        ]
        _, member = account(client, "member")
        _, viewer = account(client, "viewer")
        private = client.post("/v1/conversations", json={"name": "Owner thread"}).raise_for_status().json()["id"]
        assert client.get(PATH, headers=viewer).status_code == 403
        assert client.get(PATH, headers=member, params={"conversation_id": private}).status_code == 404
        assert discovery == []

        result = client.get(PATH, headers=member).raise_for_status()
        groups = {item["provider"]: item for item in result.json()["providers"]}
        assert result.headers["cache-control"] == "no-store"
        assert "fixture-key" not in result.text and "private upstream error" not in result.text
        assert groups["openrouter"]["models"][1] == {
            "id": FREE, "configured": False, "listed": True, "images": True, "context_tokens": 32768,
        }
        assert [item["id"] for item in groups["aihorde"]["models"]] == [HORDE, HORDE_ALTERNATE]
        assert [item["availability"] for item in groups["aihorde"]["models"]] == [
            {"workers": 1, "queued_jobs": 0, "eta_seconds": 0},
            {"workers": 2, "queued_jobs": None, "eta_seconds": None},
        ]
        assert groups["groq"]["status"] == "unavailable"
        assert groups["groq"]["models"][0]["configured"]
        assert client.get(PATH, headers=member).json() == result.json()
        assert sorted(discovery) == ["aihorde.net", "api.groq.com", "openrouter.ai"]

        aid = create(client, routes=[["openrouter", DEFAULTS["openrouter"][1]]])
        assert client.get(PATH, headers=member, params={"agent_id": aid}).status_code == 404
        publish(client, aid, "public")
        managed = client.post("/v1/conversations", headers=member,
                              json={"name": "Agent thread", "agent_id": aid}).raise_for_status().json()["id"]
        groups = client.get(PATH, headers=member, params={"conversation_id": managed}).json()["providers"]
        assert [group["provider"] for group in groups] == ["openrouter"]
        assert [item["id"] for item in groups[0]["models"]] == [DEFAULTS["openrouter"][1]]

        run = "/v1/runs"
        for provider, model, cid in (("openrouter", "example/paid", None), ("aihorde", "worker/offline", None),
                                     ("openrouter", FREE, managed), ("groq", "other-model", None)):
            denied = client.post(run, headers=member, json={"prompt": "Test", "conversation_id": cid,
                                                           "route": {"provider": provider, "model": model}})
            assert denied.status_code == 422
        assert not submitted

        for provider, model in (("openrouter", FREE), ("aihorde", HORDE_ALTERNATE)):
            started = client.post(run, headers=member, json={"prompt": "Test", "route": {
                "provider": provider, "model": model,
            }}).raise_for_status().json()
            wait(client, f"{run}/{started['id']}", lambda result: result["status"] == "completed", headers=member)
        assert submitted == [FREE, HORDE_ALTERNATE]
        assert [provider.model for provider in state.router.providers] == [
            DEFAULTS["openrouter"][1], HORDE, GROQ_ROUTE[1],
        ]
        state.settings = replace(settings, ai_horde_model=HORDE)
        horde = next(group for group in client.get(PATH, headers=member).json()["providers"]
                     if group["provider"] == "aihorde")
        assert [item["id"] for item in horde["models"]] == [HORDE]
        assert client.post(run, headers=member, json={"prompt": "Test", "route": {
            "provider": "aihorde", "model": HORDE_ALTERNATE,
        }}).status_code == 422
        state.router.providers[1] = AIHordeProvider(
            ProviderConfig("aihorde", AI_HORDE_BASE, "worker/offline", key), state.tool_client)
        state.settings = replace(settings, ai_horde_model="worker/offline")
        horde = next(group for group in client.get(PATH, headers=member).json()["providers"]
                     if group["provider"] == "aihorde")
        assert horde == {"provider": "aihorde", "status": "live", "models": []}
