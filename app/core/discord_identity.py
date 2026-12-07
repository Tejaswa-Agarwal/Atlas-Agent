"""Link an Atlas account to the Discord user authenticated by an interaction."""
import secrets
import time

from fastapi import HTTPException

from app.core.team import User, digest, row

LINK_ROLES = ("owner", "admin", "member")
LINK_LIFETIME = 600


async def link_status(team, uid):
    record = await row(team.db, """
        SELECT discord_id, (SELECT expires_at FROM discord_link_challenges WHERE user_id=? AND expires_at>?)
        FROM users WHERE id=?
    """, (uid, int(time.time()), uid))
    if record is None:
        raise HTTPException(404, "Account not found")
    linked, expires = record
    return {"discord_id": linked, "expires_at": expires}


async def create_challenge(team, actor, discord_id):
    code = secrets.token_urlsafe(32)
    expires = int(time.time()) + LINK_LIFETIME
    async with team.change(actor, "discord_link_requested", actor.id, LINK_ROLES) as db:
        if await row(db, "SELECT 1 FROM users WHERE id=? AND discord_id IS NOT NULL", (actor.id,)):
            raise HTTPException(409, "Disconnect your current Discord account before linking another")
        await db.execute("""
            INSERT INTO discord_link_challenges(user_id,expected_discord_id,code_hash,expires_at)
            VALUES(?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET expected_discord_id=excluded.expected_discord_id,
                code_hash=excluded.code_hash,expires_at=excluded.expires_at
        """, (actor.id, discord_id, digest(code), expires))
    return {"code": code, "expires_at": expires}


async def redeem(team, discord_id, code):
    if len(code) != 43:
        raise HTTPException(400, "This link code is invalid or expired")
    key = digest(code)
    match = "SELECT user_id FROM discord_link_challenges WHERE code_hash=? AND expected_discord_id=? AND expires_at>?"
    args = (key, discord_id, int(time.time()))
    challenge = await row(team.db, match, args)
    if challenge is None:
        raise HTTPException(400, "This link code is invalid or expired")
    uid = challenge[0]
    actor = await team.access(uid, None)
    async with team.change(actor, "discord_link_verified", uid, LINK_ROLES) as db:
        # Recheck after taking the write lock. A concurrent revoke or replacement invalidates the code.
        if not await row(db, match + " AND user_id=?", (key, discord_id, int(time.time()), uid)):
            raise HTTPException(400, "This link code is invalid or expired")
        cursor = await db.execute("UPDATE users SET discord_id=? WHERE id=? AND discord_id IS NULL", (discord_id, uid))
        if cursor.rowcount != 1:
            raise HTTPException(409, "This Atlas account already has a Discord link")
        await db.execute("DELETE FROM discord_link_challenges WHERE user_id=?", (uid,))


async def unlink(team, actor, uid):
    roles = (*LINK_ROLES, "viewer") if uid == actor.id else ("owner", "admin")
    async with team.change(actor, "discord_link_revoked", uid, roles) as db:
        target = await row(db, "SELECT role FROM users WHERE id=?", (uid,))
        if target is None:
            raise HTTPException(404, "Account not found")
        if uid != actor.id and target[0] in {"owner", "admin"}:
            current = await row(db, "SELECT role FROM users WHERE id=?", (actor.id,))
            User(actor.id, current[0]).require("owner")
        await db.execute("UPDATE users SET discord_id=NULL WHERE id=?", (uid,))
        await db.execute("DELETE FROM discord_link_challenges WHERE user_id=?", (uid,))
