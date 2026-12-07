import asyncio
import sqlite3
import socket
import sys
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
    import discord

    calls = []
    closed = []

    class Bot:
        def __init__(self):
            self.ready = False

        async def login(self, token):
            self.token = token
            calls.append(token)
            if token == "rejected-fixture":
                raise discord.LoginFailure(token)

        async def connect(self, *, reconnect):
            assert not reconnect
            self.ready = True
            await asyncio.Event().wait()

        async def wait_until_ready(self):
            while not self.ready:
                await asyncio.sleep(.01)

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
        assert wait(c, "ready").json()["message_mode"] == "slash"
        member = c.post("/v1/users", json={"name": "Member", "confirm": True}).raise_for_status().json()
        member_auth = {"Authorization": "Bearer " + member["token"]}
        assert c.get(PATH, headers=member_auth).status_code == 403
        assert c.put(PATH, headers=member_auth, json={"enabled": False, "confirm": True}).status_code == 403
        assert c.put(PATH, json={"enabled": True, "token": "owner-fixture", "confirm": True}).status_code == 422
        c.put(PATH, json={"enabled": True, "token": "rejected-fixture", "confirm": True}).raise_for_status()
        failed = wait(c, "failed")
        assert failed.json()["source"] == "saved" and failed.headers["cache-control"] == "no-store"
        assert c.get("/health").json() == {"status": "ok", "discord": "disconnected"}
        assert "Replace the Discord bot token" in failed.json()["error"]
        assert "[invalid_token]" in caplog.text
        assert "rejected-fixture" not in failed.text + caplog.text
        c.put(PATH, json={"enabled": True, "token": "managed-fixture", "message_mode": "mentions", "confirm": True}).raise_for_status()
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
        assert wait(c, "disabled").json()["message_mode"] == "mentions"
        c.put(PATH, json={"enabled": True, "confirm": True}).raise_for_status()
        assert wait(c, "ready").json()["source"] == "saved"
        c.request("DELETE", PATH, json={"confirm": True}).raise_for_status()
        assert wait(c, "ready").json()["source"] == "environment"
        assert c.get(PATH).json()["message_mode"] == "slash"
        assert c.get("/health").json()["discord"] == "ready"


def test_discord_retries_dns_and_reports_missing_dependencies(tmp_path, monkeypatch, caplog):
    attempts = []

    @asynccontextmanager
    async def unavailable(_):
        attempts.append(1)
        raise socket.gaierror("private diagnostic")
        yield

    monkeypatch.setattr(discord_connection, "open_bot", unavailable)
    monkeypatch.setattr(discord_connection.random, "uniform", lambda *_: 0)
    config = Settings(SecretStr("owner-fixture"), tmp_path / "atlas.sqlite3", (),
                      discord_token=SecretStr("deployment-fixture"))

    def wait(client, expected):
        for _ in range(100):
            status = client.get(PATH).raise_for_status().json()
            if status["status"] == expected:
                return status
            time.sleep(.02)
        raise AssertionError(status)

    with TestClient(create_app(config), headers=AUTH) as client:
        assert "DNS lookup" in wait(client, "failed")["error"]
        assert len(attempts) == 4
        assert "private diagnostic" not in caplog.text

        @asynccontextmanager
        async def missing(_):
            raise ImportError("optional dependency")
            yield

        monkeypatch.setattr(discord_connection, "open_bot", missing)
        client.post(PATH + "/reconnect", json={"confirm": True}).raise_for_status()
        status = wait(client, "dependency_missing")
        assert sys.executable in status["install_command"]
        assert "requirements-discord.txt" in status["install_command"]
