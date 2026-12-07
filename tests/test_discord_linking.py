import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord

from app.interfaces.discord_bot import AtlasBot

LINK = "/v1/me/discord"
CONFIRM = {"confirm": True}


def auth(user):
    return {"Authorization": "Bearer " + user["token"]}


def register(client, name, **fields):
    return client.post("/v1/users", json={**CONFIRM, "name": name, **fields}).raise_for_status().json()


def test_discord_link_lifecycle(team):
    client, database = team
    member = register(client, "Member")
    admin = register(client, "Admin", role="admin")
    viewer = register(client, "Viewer", role="viewer")

    def link(user, discord_id):
        return client.post(LINK, headers=auth(user), json={**CONFIRM, "discord_id": discord_id})

    async def run_command(discord_id, code, guild=None):
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=discord_id), guild_id=guild,
            channel=MagicMock(spec=discord.DMChannel), response=AsyncMock(), followup=AsyncMock(),
        )
        async with AtlasBot(client.app.state) as bot:
            await bot.tree.get_command("atlas_link").callback(interaction, code)
        if guild is not None:
            return interaction.response.send_message.await_args.args[0]
        return interaction.followup.send.await_args.args[0]

    assert link(viewer, "100").status_code == 403
    old_code = link(member, "100").raise_for_status().json()["code"]
    response = link(member, "100").raise_for_status()
    code = response.json()["code"]
    assert response.headers["Cache-Control"] == "no-store"
    status = client.get(LINK, headers=auth(member)).json()
    assert status == {"discord_id": None, "expires_at": response.json()["expires_at"]}
    with sqlite3.connect(database) as db:
        expected, hash_value = db.execute("SELECT expected_discord_id,code_hash FROM discord_link_challenges").fetchone()
        assert expected == "100" and code != hash_value and len(hash_value) == 64

    assert "invalid or expired" in client.portal.call(run_command, 100, old_code)
    assert "invalid or expired" in client.portal.call(run_command, 101, code)
    assert "direct message" in client.portal.call(run_command, 100, code, 20)
    assert "Discord linked" in client.portal.call(run_command, 100, code)
    assert "invalid or expired" in client.portal.call(run_command, 100, code)
    assert client.get(LINK, headers=auth(member)).json() == {"discord_id": "100", "expires_at": None}
    assert client.get(LINK, headers=auth(admin)).json()["discord_id"] is None
    assert link(member, "200").status_code == 409

    duplicate = link(admin, "100").raise_for_status().json()["code"]
    assert "Conflicting identity" in client.portal.call(run_command, 100, duplicate)
    revoked = f"/v1/users/{member['id']}/discord"
    assert client.request("DELETE", revoked, headers=auth(viewer), json=CONFIRM).status_code == 403
    client.request("DELETE", revoked, headers=auth(admin), json=CONFIRM).raise_for_status()
    assert client.get(LINK, headers=auth(member)).json()["discord_id"] is None
    assert "Discord linked" in client.portal.call(run_command, 100, duplicate)
    assert client.request("DELETE", f"/v1/users/{admin['id']}/discord",
                          headers=auth(member), json=CONFIRM).status_code == 403
    client.request("DELETE", LINK, headers=auth(admin), json=CONFIRM).raise_for_status()
    assert client.get(LINK, headers=auth(admin)).json()["discord_id"] is None

    expired = link(member, "200").raise_for_status().json()["code"]
    with sqlite3.connect(database) as db:
        db.execute("UPDATE discord_link_challenges SET expires_at=0 WHERE user_id=?", (member["id"],))
    assert "invalid or expired" in client.portal.call(run_command, 200, expired)
    pending = link(member, "200").raise_for_status().json()["code"]
    client.request("DELETE", revoked, headers=auth(admin), json=CONFIRM).raise_for_status()
    assert "invalid or expired" in client.portal.call(run_command, 200, pending)
    audit = client.get("/v1/team/audit").text
    assert "discord_link_verified" in audit and "discord_link_revoked" in audit
    assert all(value not in audit for value in (old_code, code, duplicate, expired, pending))


def test_admin_cannot_remove_peer_or_owner_discord_link(team):
    client, _ = team
    admin = register(client, "Admin", role="admin")
    peer = register(client, "Peer", role="admin", discord_id="200")
    for uid in ("owner", peer["id"]):
        response = client.request("DELETE", f"/v1/users/{uid}/discord", headers=auth(admin), json=CONFIRM)
        assert response.status_code == 403
    assert client.get(LINK, headers=auth(peer)).json()["discord_id"] == "200"
