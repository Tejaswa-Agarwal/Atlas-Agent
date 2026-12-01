import asyncio
import secrets
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ProviderConfig, Settings
from app.database.store import open_database
from app.main import create_app
from app.providers.compatible import retry_delay

MESSAGES = [{"role": "user", "content": "Remember blue"}, {"role": "assistant", "content": "OK"},
            {"role": "user", "content": "Which color?"}]


@pytest.fixture
def harness(tmp_path):
    providers = tuple(ProviderConfig(name, f"https://{name}.test/v1", f"{name}-model",
                                     SecretStr(secrets.token_hex(16))) for name in ("nvidia", "openrouter"))
    settings = Settings(SecretStr(secrets.token_hex(32)), tmp_path / "db/atlas.sqlite3", providers)
    calls = []

    def client(handler):
        def upstream(request):
            import json
            provider = next(p for p in providers if request.url.host == f"{p.name}.test")
            assert request.url.path == "/v1/chat/completions"
            assert request.headers["authorization"] == "Bearer " + provider.key.get_secret_value()
            body = json.loads(request.content)
            assert body["model"] == provider.model
            assert body["messages"] == MESSAGES
            calls.append(provider.name)
            return handler(provider.name)
        return TestClient(create_app(settings, httpx.MockTransport(upstream)),
                          headers={"Authorization": "Bearer " + settings.token.get_secret_value()})
    return client, calls, settings


def success():
    return httpx.Response(200, json={"choices": [{"message": {"content": "Blue"}}]})


def ask(client):
    return client.post("/v1/chat", json={"messages": MESSAGES})


@pytest.mark.parametrize("fault,attempts", [("auth", 1), ("limit", 1), ("embedded", 1),
                                            ("malformed", 1), ("server", 3), ("timeout", 3), ("network", 3)])
def test_fallback_and_cooldown(harness, fault, attempts):
    factory, calls, settings = harness

    def upstream(name):
        if name == "openrouter":
            return success()
        if fault == "timeout":
            raise httpx.ReadTimeout("timeout")
        if fault == "network":
            raise httpx.ConnectError("network")
        return {"auth": httpx.Response(401), "limit": httpx.Response(429, headers={"Retry-After": "60"}),
                "embedded": httpx.Response(200, json={"error": {"code": 429}}),
                "malformed": httpx.Response(200, text="<html>"), "server": httpx.Response(503)}[fault]

    with factory(upstream) as client:
        response = ask(client)
        assert response.status_code == 200
        assert response.json()["provider"] == "openrouter"
        assert response.json()["reply"] == "Blue"
        assert ask(client).status_code == 200
        assert calls == ["nvidia"] * attempts + ["openrouter"] * 2
    with sqlite3.connect(settings.database) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        assert db.execute("SELECT outcome,provider FROM chat_requests WHERE id=?",
                          (response.json()["request_id"],)).fetchone() == ("success", "openrouter")


def test_primary_and_restart(harness):
    factory, calls, settings = harness
    for _ in range(2):
        with factory(lambda _: success()) as client:
            assert client.get("/health").json() == {"status": "ok"}
            assert ask(client).json()["provider"] == "nvidia"
    assert calls == ["nvidia"] * 2
    with sqlite3.connect(settings.database) as db:
        assert db.execute("SELECT count(*) FROM chat_requests").fetchone() == (2,)


def test_recovers_on_retry(harness):
    factory, calls, _ = harness
    with factory(lambda _: httpx.Response(500) if len(calls) == 1 else success()) as client:
        assert ask(client).json()["provider"] == "nvidia"
    assert calls == ["nvidia", "nvidia"]


@pytest.mark.parametrize("upstream,status,count", [(401, 503, 2), (400, 422, 1)])
def test_failure(harness, upstream, status, count):
    factory, calls, _ = harness
    with factory(lambda _: httpx.Response(upstream, text="private diagnostic")) as client:
        response = ask(client)
        assert response.status_code == status
        assert "private diagnostic" not in response.text
        assert response.headers["x-request-id"]
    assert len(calls) == count


def test_reject_before_inference(harness):
    factory, calls, _ = harness
    with factory(lambda _: success()) as client:
        assert client.post("/v1/chat", json={"messages": []}).status_code == 422
        assert client.post("/v1/chat", headers={"Authorization": "Bearer invalid"},
                           json={"messages": MESSAGES}).status_code == 401
    assert not calls


def test_configuration(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ("ATLAS_API_TOKEN", "ATLAS_PROVIDER_PRIORITY", "NVIDIA_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    assert not Settings.load().token.get_secret_value()
    monkeypatch.setenv("ATLAS_API_TOKEN", "short")
    with pytest.raises(ValueError, match="ATLAS_API_TOKEN"):
        Settings.load()
    monkeypatch.setenv("ATLAS_API_TOKEN", secrets.token_hex(32))
    assert Settings.load().providers == ()
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=fixture\nNVIDIA_API_KEY=fixture\n")
    monkeypatch.setenv("ATLAS_PROVIDER_PRIORITY", "openrouter,nvidia")
    assert [p.name for p in Settings.load().providers] == ["openrouter", "nvidia"]
    for provider in ("NVIDIA", "OPENROUTER"):
        monkeypatch.setenv(f"{provider}_MODEL", "paid-model")
        with pytest.raises(ValueError, match="free-only"):
            Settings.load()
        monkeypatch.delenv(f"{provider}_MODEL")
    monkeypatch.setenv("NVIDIA_BASE_URL", "http://unsafe.test")
    with pytest.raises(ValueError, match="endpoint"):
        Settings.load()


def test_unknown_schema(tmp_path):
    path = tmp_path / "db"
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version=999")

    async def open_newer():
        async with open_database(path):
            pytest.fail("accepted newer schema")

    with pytest.raises(RuntimeError, match="schema"):
        asyncio.run(open_newer())


def test_retry_after():
    assert retry_delay("120") == 120
    assert retry_delay("garbage") == 0
    assert retry_delay("Wed, 21 Oct 2015 07:28:00 GMT") == 0


def test_primary_reenters_after_cooldown(harness):
    from time import monotonic

    factory, calls, _ = harness
    with factory(lambda _: httpx.Response(429) if len(calls) == 1 else success()) as client:
        assert ask(client).json()["provider"] == "openrouter"
        client.app.state.router.cooldowns["nvidia"] = monotonic() - 1
        assert ask(client).json()["provider"] == "nvidia"
