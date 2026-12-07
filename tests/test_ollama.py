import asyncio
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ProviderConfig, Settings, local_ollama_route
from app.main import create_app
from app.providers.ollama import OllamaProvider

BASE = "http://127.0.0.1:11434"
MODEL = "sandbox:latest"
AUTH = {"Authorization": "Bearer fixture-owner"}


@pytest.mark.parametrize(("base", "model"), [
    ("https://ollama.com", "sandbox"), ("http://localhost:11434", "sandbox"),
    ("http://127.0.0.1:11434/api", "sandbox"), (BASE, "model:cloud"), (BASE, "model:20b-cloud"),
])
def test_reject_nonlocal_ollama_routes(base, model):
    with pytest.raises(ValueError):
        local_ollama_route(base, model)


def test_native_ollama_lifecycle_stream_and_fallback(tmp_path):
    route = local_ollama_route(BASE, "sandbox")
    fallback = ProviderConfig("fallback", "https://backup.test", "backup", SecretStr("backup-key"))
    config = Settings(SecretStr("fixture-owner"), tmp_path / "atlas.sqlite3", (fallback,), ollama_route=route)
    native = []

    class Chunks(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"message":{"content":"Local'
            yield b' answer"},"done":false}\n{"message":{"content":""},"done":true}\n'

    def transport(request):
        if request.url.host == "backup.test":
            assert request.headers["authorization"] == "Bearer backup-key"
            return httpx.Response(200, json={"choices": [{"message": {"content": "Fallback"}}]})
        assert request.url.host == "127.0.0.1"
        assert "authorization" not in request.headers
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": MODEL}, {"name": "other:latest"}]})
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert body["model"] == MODEL and body["stream"] is True
        assert body["options"]["num_predict"] == 1024
        native.append(body)
        if body["messages"][-1]["content"] == "fail":
            return httpx.Response(503)
        return httpx.Response(200, stream=Chunks())

    def start():
        return TestClient(create_app(config, httpx.MockTransport(transport)), headers=AUTH)

    setup = "/v1/provider-setup/ollama"
    edit = {"base_url": BASE, "model": MODEL, "confirm": True, "enabled": False}
    with start() as c:
        assert c.get(setup + "/models").json() == {"models": [MODEL]}
        assert c.put(setup, json={**edit, "key": "do-not-send"}).status_code == 422
        assert c.post(setup + "/test").is_success
        thread = c.post("/v1/conversations", json={"name": "Local"}).json()["id"]
        c.put(f"/v1/conversations/{thread}/routes", json={"provider": "ollama", "model": MODEL}).raise_for_status()
        run = c.post("/v1/runs", json={"conversation_id": thread, "prompt": "hello"}).raise_for_status().json()["id"]
        for _ in range(120):
            result = c.get("/v1/runs/" + run).json()
            if result["status"] != "running":
                break
            time.sleep(.025)
        assert result["status"] == "completed"
        assert [e["value"] for e in result["events"] if e["kind"] == "text"] == ["Local answer"]
        c.put("/v1/admin/routing", json={"confirm": True, "providers": [
            {"name": "ollama", "max_tokens": 1024}, {"name": "fallback", "max_tokens": 1024},
        ], "policy": {"retries": 0, "timeout_seconds": 10, "cooldown_seconds": 5}}).raise_for_status()
        reply = c.post("/v1/chat", json={"messages": [{"role": "user", "content": "fail"}]}).raise_for_status().json()
        assert reply["provider"] == "fallback"
        assert native[-1]["messages"][0]["content"] == "fail"
        c.put(setup, json=edit).raise_for_status()
    with start() as c:
        listed = c.get("/v1/provider-setup").json()
        assert next(item for item in listed if item["name"] == "ollama")["enabled"] is False
        assert all(item["name"] != "ollama" for item in c.get("/v1/admin/overview").json()["providers"])


def test_native_ollama_rejects_remote_alias_and_translates_tool_and_image_messages():
    from app.providers.base import ProviderError

    async def scenario():
        remote = True

        def transport(request):
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": MODEL, **({"remote_host": "https://elsewhere.invalid"} if remote else {})}]})
            assert not remote
            body = json.loads(request.content)
            assert body["messages"][0] == {"role": "user", "content": "Inspect", "images": ["aW1hZ2U="]}
            assert body["messages"][-1] == {"role": "tool", "content": "sample result", "tool_name": "utc_now"}
            assert body["messages"][-2]["tool_calls"][0]["function"]["arguments"] == {}
            frame = {"done": True, "message": {"tool_calls": [{"function": {"name": "utc_now", "arguments": {}}}]}}
            return httpx.Response(200, content=json.dumps(frame).encode())

        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            provider = OllamaProvider(ProviderConfig("ollama", BASE, MODEL, SecretStr("")), client)
            with pytest.raises(ProviderError, match="not_found"):
                await provider.complete([{"role": "user", "content": "hello"}], [])
            remote = False
            messages = [
                {"role": "user", "content": [{"type": "text", "text": "Inspect"},
                                             {"type": "image_url", "image_url": {"url": "data:image/png;base64,aW1hZ2U="}}]},
                {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "one", "function": {"name": "utc_now", "arguments": "{}"}},
                ]},
                {"role": "tool", "tool_call_id": "one", "content": "sample result"},
            ]
            turn = await provider.complete(messages, [{"type": "function", "function": {"name": "utc_now"}}])
            assert turn.tool_calls[0].function.arguments == "{}"

    asyncio.run(scenario())
