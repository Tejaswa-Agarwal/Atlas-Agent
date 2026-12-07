import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import DEFAULTS, GEMINI_ROUTE, ProviderConfig, Settings
from app.main import create_app
from app.providers.gemini import native_payload


def test_gemini_native_payload_handles_system_tool_and_image_parts():
    messages = [
        {"role": "system", "content": "Be concise."},
        {"role": "user", "content": [{"type": "text", "text": "Describe"},
                                     {"type": "image_url", "image_url": {"url": "data:image/png;base64,aW1hZ2U="}}]},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call-1", "function": {"name": "utc_now", "arguments": "{}"}}
        ]},
        {"role": "tool", "content": "fixture", "tool_call_id": "call-1"},
    ]
    tools = [{"function": {"name": "utc_now", "parameters": {"type": "object"}}}]
    payload = native_payload(messages, tools, 80)
    assert payload["systemInstruction"] == {"parts": [{"text": "Be concise."}]}
    assert payload["generationConfig"]["maxOutputTokens"] == 80
    assert payload["contents"][0]["parts"][1] == {"inlineData": {"mimeType": "image/png", "data": "aW1hZ2U="}}
    assert payload["contents"][1] == {"role": "model", "parts": [{"functionCall": {"name": "utc_now", "args": {}}}]}
    assert payload["contents"][2]["parts"][0]["functionResponse"] == {"name": "utc_now", "response": {"output": "fixture"}}
    assert payload["tools"][0]["functionDeclarations"][0]["parametersJsonSchema"] == {"type": "object"}


def sse(*events):
    return b"".join(("data: " + json.dumps(event) + "\r\n\r\n").encode() for event in events)


@pytest.mark.parametrize("failure_status", [429, 302])
def test_gemini_lifecycle_stream_and_fallback(tmp_path, failure_status):
    base, model = GEMINI_ROUTE
    fallback = ProviderConfig("openrouter", *DEFAULTS["openrouter"], SecretStr("fixture-backup"))
    key = "fixture-gemini-key"
    db = tmp_path / "atlas.sqlite3"
    native = []

    class Chunks(httpx.AsyncByteStream):
        async def __aiter__(self):
            data = sse({"candidates": [{"content": {"parts": [{"text": "Internal", "thought": True}, {"text": "Native "}]}}]},
                       {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Gemini"}]}}]})
            yield data[:8]
            yield data[8:]

    def transport(request):
        if request.url.host == "openrouter.ai":
            assert request.headers["authorization"] == "Bearer fixture-backup"
            assert "x-goog-api-key" not in request.headers
            return httpx.Response(200, json={"choices": [{"message": {"content": "Fallback"}}]})
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.headers["x-goog-api-key"] == key
        assert "authorization" not in request.headers
        if request.method == "GET":
            assert not request.url.query
            assert request.url.path == f"/v1beta/models/{model}"
            return httpx.Response(200, json={"name": "models/" + model, "supportedGenerationMethods": ["generateContent"]})
        assert request.url.path == f"/v1beta/models/{model}:streamGenerateContent"
        assert dict(request.url.params) == {"alt": "sse"}
        body = json.loads(request.content)
        assert body["generationConfig"]["temperature"] == 0.6
        assert body["generationConfig"]["topP"] == 0.85
        assert "top_p" not in body and "top_p" not in body["generationConfig"]
        prompt = body["contents"][0]["parts"][0]["text"]
        native.append(prompt)
        if prompt == "fail":
            return httpx.Response(failure_status, headers={"Retry-After": "15", "Location": "https://elsewhere.invalid"})
        return httpx.Response(200, stream=Chunks())

    def start(approved):
        cfg = Settings(SecretStr("fixture-owner"), db, (fallback,), gemini_free_tier=approved)
        return TestClient(create_app(cfg, httpx.MockTransport(transport)),
                          headers={"Authorization": "Bearer fixture-owner"})

    setup = "/v1/provider-setup/gemini"
    edit = {"base_url": base, "model": model, "confirm": True, "enabled": True, "key": key}
    with start(False) as c:
        assert c.put(setup, json=edit).status_code == 422
    with start(True) as c:
        assert c.put(setup, json={**edit, "key": "fixture-backup"}).status_code == 422
        assert c.put(setup, json={**edit, "base_url": "https://elsewhere.invalid"}).status_code == 422
        assert c.put(setup, json={**edit, "model": "gemini-other"}).status_code == 422
        c.put(setup, json=edit).raise_for_status()
        c.put("/v1/admin/provider-sampling/gemini", json={
            "model": model, "confirm": True, "temperature": 0.6, "top_p": 0.85,
        }).raise_for_status()
        assert c.get(setup + "/models").json() == {"models": [model]}
        assert key not in c.get("/v1/provider-setup").text
        thread = c.post("/v1/conversations", json={"name": "Gemini"}).json()["id"]
        c.put(f"/v1/conversations/{thread}/routes", json={"provider": "gemini", "model": model}).raise_for_status()
        run = c.post("/v1/runs", json={"conversation_id": thread, "prompt": "hello"}).raise_for_status().json()["id"]
        for _ in range(120):
            result = c.get("/v1/runs/" + run).json()
            if result["status"] != "running":
                break
            time.sleep(.025)
        assert result["status"] == "completed"
        assert [e["value"] for e in result["events"] if e["kind"] == "text"] == ["Native ", "Gemini"]
        c.put("/v1/admin/routing", json={"confirm": True, "providers": [
            {"name": "gemini", "max_tokens": 1024}, {"name": "openrouter", "max_tokens": 1024},
        ]}).raise_for_status()
        reply = c.post("/v1/chat", json={"messages": [{"role": "user", "content": "fail"}]}).raise_for_status().json()
        assert reply["provider"] == "openrouter"
        assert native == ["hello", "fail"]
    with start(False) as c:
        assert c.post(setup + "/test").status_code == 404
        assert all(item["name"] != "gemini" for item in c.get("/v1/admin/overview").json()["providers"])
    with start(True) as c:
        c.request("DELETE", setup, json={"confirm": True}).raise_for_status()
        assert c.post(setup + "/test").status_code == 422
