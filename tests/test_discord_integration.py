import asyncio
import sqlite3
import time
from contextlib import asynccontextmanager

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.core import discord_connection
from app.main import create_app

PATH = "/v1/integrations/discord"
AUTH = {"Authorization": "Bearer owner-fixture"}


def test_discord_browser_configuration_lifecycle(tmp_path, monkeypatch, caplog):
    calls = []
    closed = []

    class Bot:
        def __init__(self):
            self.ready = False

        async def login(self, token):
            self.token = token
            calls.append(token)
            if token == "rejected-fixture":
                raise RuntimeError(token)

        async def connect(self, *, reconnect):
            assert reconnect
            self.ready = True
            await asyncio.Event().wait()

        def is_ready(self):
            return self.ready

    @asynccontextmanager
    async def open_bot(_):
        bot = Bot()
        try:
            yield bot
        finally:
            closed.append(bot.token)

    monkeypatch.setattr(discord_connection, "open_bot", open_bot)
    path = tmp_path / "installation.sqlite3"
    config = Settings(SecretStr("owner-fixture"), path, (), discord_token=SecretStr("deployment-fixture"))

    def open_client():
        return TestClient(create_app(config), headers=AUTH)

    def wait(client, status):
        for _ in range(100):
            response = client.get(PATH)
            if response.json()["status"] == status:
                return response
            time.sleep(.02)
        raise AssertionError(response.json())

    with open_client() as c:
        assert wait(c, "ready").json()["source"] == "environment"
        member = c.post("/v1/users", json={"name": "Member", "confirm": True}).raise_for_status().json()
        member_auth = {"Authorization": "Bearer " + member["token"]}
        assert c.get(PATH, headers=member_auth).status_code == 403
        assert c.put(PATH, headers=member_auth, json={"enabled": False, "confirm": True}).status_code == 403
        assert c.put(PATH, json={"enabled": True, "token": "owner-fixture", "confirm": True}).status_code == 422
        c.put(PATH, json={"enabled": True, "token": "rejected-fixture", "confirm": True}).raise_for_status()
        failed = wait(c, "failed")
        assert failed.json()["source"] == "saved" and failed.headers["cache-control"] == "no-store"
        assert c.get("/health").json() == {"status": "ok", "discord": "disconnected"}
        assert "rejected-fixture" not in failed.text + caplog.text
        c.put(PATH, json={"enabled": True, "token": "managed-fixture", "confirm": True}).raise_for_status()
        assert wait(c, "ready").json()["enabled"]
        c.post(PATH + "/reconnect", json={"confirm": True}).raise_for_status()
        assert wait(c, "ready").json()["status"] == "ready"
        assert calls.count("managed-fixture") == 2
        assert closed[:3] == ["deployment-fixture", "rejected-fixture", "managed-fixture"]
        c.put(PATH, json={"enabled": False, "confirm": True}).raise_for_status()
        assert wait(c, "disabled").json()["has_token"]
        assert c.get("/v1/admin/overview").json()["discord"] == "disabled"
        assert c.post(PATH + "/reconnect", json={"confirm": True}).status_code == 409
        assert "managed-fixture" not in c.get("/v1/team/audit").text
        with sqlite3.connect(path) as db:
            assert b"managed-fixture" not in db.execute("SELECT encrypted_token FROM discord_integration").fetchone()[0]

    with open_client() as c:
        assert wait(c, "disabled").json()["source"] == "saved"
        c.put(PATH, json={"enabled": True, "confirm": True}).raise_for_status()
        assert wait(c, "ready").json()["source"] == "saved"
        c.request("DELETE", PATH, json={"confirm": True}).raise_for_status()
        assert wait(c, "ready").json()["source"] == "environment"
        assert c.get("/health").json()["discord"] == "ready"
