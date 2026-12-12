"""Identity, administrative writes, and access-controlled session storage."""
import asyncio
import hashlib
import json
import secrets
import sqlite3
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import uuid4

import aiosqlite
from fastapi import HTTPException

from app.core import agents
from app.core.agent_settings import identity_reply, resolve
from app.memory import automatic, context, conversation_summary
from app.core.executor import TASK_TIMEOUT
from app.memory import store as memory


@dataclass(frozen=True)
class User:
    id: str
    role: str

    def require(self, *roles):
        if self.role not in roles:
            raise HTTPException(403, "Insufficient permission")


async def row(db, sql, args=()):
    async with db.execute(sql, args) as cursor:
        return await cursor.fetchone()


async def principal(db, field, value):
    query = {"token": "SELECT id,role FROM users WHERE token_hash=? AND suspended_at IS NULL",
             "discord": "SELECT id,role FROM users WHERE discord_id=? AND suspended_at IS NULL"}[field]
    record = await row(db, query, (value,))
    if not record:
        raise HTTPException(401, "Unrecognized identity")
    return User(*record)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Team:
    def __init__(self, db, path):
        self.db = db
        self.path = path
        self.locks = [asyncio.Lock() for _ in range(64)]

    @asynccontextmanager
    async def change(self, actor, action, subject, roles):
        # A dedicated connection keeps unrelated chat writes outside this transaction.
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys=ON")
            await db.execute("BEGIN IMMEDIATE")
            current = await row(db, "SELECT role FROM users WHERE id=? AND suspended_at IS NULL", (actor.id,))
            if not current:
                raise HTTPException(403, "Account access changed")
            if actor.role != current[0]:
                raise HTTPException(403, "Account role changed")
            User(actor.id, current[0]).require(*roles)
            try:
                yield db
                await db.execute("INSERT INTO team_audit(actor,action,subject) VALUES (?,?,?)",
                                 (actor.id, action, subject))
                await db.commit()
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Conflicting identity, channel, or membership") from None

    async def register(self, actor, name, role, discord_id):
        uid = uuid4().hex
        token = secrets.token_urlsafe(32)
        async with self.change(actor, "register", uid, ("owner", "admin")) as db:
            if role == "admin" and actor.role != "owner":
                raise HTTPException(403, "Owner permission required")
            await db.execute("INSERT INTO users(id,name,role,token_hash,discord_id) VALUES(?,?,?,?,?)",
                             (uid, name, role, digest(token), discord_id))
        return {"id": uid, "name": name, "role": role, "token": token}

    async def role(self, actor, uid, role):
        async with self.change(actor, "role."+role, uid, ("owner",)) as db:
            cursor = await db.execute("UPDATE users SET role=? WHERE id=? AND role!='owner' AND NOT EXISTS(SELECT 1 FROM account_deletions WHERE user_id=users.id)", (role, uid))
            if cursor.rowcount != 1:
                raise HTTPException(404, "Mutable user not found")

    async def project(self, actor, name, channel):
        pid = uuid4().hex
        async with self.change(actor, "create_project", pid, ("owner", "admin")) as db:
            await db.execute("INSERT INTO projects VALUES(?,?,?,?)", (pid, name, channel, actor.id))
            await db.execute("INSERT INTO project_members VALUES(?,?)", (pid, actor.id))
        return {"id": pid, "name": name}

    async def membership(self, actor, pid, uid, enabled):
        async with self.change(actor, "join" if enabled else "remove", f"{pid}/{uid}", ("owner","admin")) as db:
            if not await row(db, "SELECT 1 FROM projects WHERE id=? AND (created_by=? OR ?='owner')",
                             (pid, actor.id, actor.role)):
                raise HTTPException(404, "Manageable project not found")
            if not await row(db, "SELECT 1 FROM users WHERE id=?", (uid,)):
                raise HTTPException(404, "User not found")
            if enabled:
                await db.execute("INSERT OR IGNORE INTO project_members VALUES(?,?)", (pid, uid))
            else:
                await db.execute("DELETE FROM project_members WHERE project_id=? AND user_id=?", (pid, uid))

    async def access(self, uid, pid, *, db=None):
        record = await row(self.db if db is None else db, """
            SELECT role FROM users WHERE id=? AND suspended_at IS NULL AND (? IS NULL OR EXISTS
            (SELECT 1 FROM project_members WHERE user_id=users.id AND project_id=?))
        """, (uid,pid,pid))
        if not record:
            raise HTTPException(404, "Session not found")
        return User(uid, record[0])

    async def conversation(self, uid, pid, cid):
        found = await row(self.db, """
            SELECT name,creator,archived,agent_id FROM conversations WHERE id=? AND project_id IS ?
            AND ((project_id IS NULL AND creator=?) OR EXISTS
                 (SELECT 1 FROM project_members WHERE project_id=conversations.project_id AND user_id=?))
        """, (cid, pid, uid, uid))
        if not found:
            raise HTTPException(404, "Conversation not found")
        detail = {"id": cid, "name": found[0], "creator": found[1], "archived": bool(found[2])}
        if found[3] is not None:
            detail["agent"] = agents.profile(await agents.lookup(self.db, found[3], uid))
        return detail

    async def tool_conversation(self, uid, pid, source, target):
        stored = await self.conversation(uid, pid, target)
        if target != source:
            origin = await self.conversation(uid, pid, source)
            if origin.get("agent", {}).get("id") != stored.get("agent", {}).get("id"):
                raise HTTPException(404, "Conversation not found")
        return stored

    async def history(self, uid, pid, limit=context.RECENT_TURNS, cid=None, before=None, include_ids=False):
        if cid is not None:
            await self.conversation(uid, pid, cid)
        await self.access(uid, pid)
        async with self.db.execute("""
            SELECT id,author,prompt,reply,
                (SELECT id FROM chat_runs WHERE result_turn=session_turns.id),
                (SELECT file_id FROM chat_runs WHERE result_turn=session_turns.id),
                CASE WHEN ? THEN (SELECT json_group_array(json_object('id', a.id, 'name', a.name, 'version',a.version,'parent_id',a.parent_id,'size', coalesce(a.size,length(a.content))))
                    FROM chat_artifacts a WHERE a.run_id=(SELECT id FROM chat_runs WHERE result_turn=session_turns.id))
                END FROM session_turns
            WHERE conversation_id IS ? AND (? IS NULL OR id < ?) AND ((project_id IS NULL AND ? IS NULL AND author=?)
               OR (project_id=? AND EXISTS (SELECT 1 FROM project_members WHERE user_id=? AND project_id=?)))
            ORDER BY id DESC LIMIT ?
        """, (include_ids,cid,before,before,pid,uid,pid,uid,pid,limit)) as cursor:
            turns = []
            for turn_id, author, prompt, reply, run_id, file_id, artifacts in reversed(await cursor.fetchall()):
                turn = {"author": author, "prompt": prompt, "reply": reply}
                if cid or include_ids:
                    turn["id"] = turn_id
                if include_ids and run_id:
                    turn.update(run_id=run_id,file_id=file_id)
                    if artifacts and artifacts != "[]":
                        turn["artifacts"] = json.loads(artifacts)
                turns.append(turn)
            return turns

    async def converse(self, user, pid, prompt, use_tools, generate, cid=None, before=None, run_id=None, *, has_attachment=False, finalize=None, model_limit=None, document_access=False, managed_agent=None, timeout=TASK_TIMEOUT):
        lock = self.locks[hash(cid or pid or user.id) % len(self.locks)]
        try:
            async with asyncio.timeout(timeout), lock:
                return await self._turn(user.id, pid, prompt, use_tools, generate, cid, before, run_id, has_attachment, finalize, model_limit, document_access, managed_agent)
        except TimeoutError:
            raise HTTPException(504, "Session request timed out") from None

    async def _turn(self, uid, pid, prompt, use_tools, generate, cid, before, run_id, has_attachment, finalize, model_limit, document_access, managed_agent):
        current = await self.access(uid, pid)
        current.require("owner", "admin", "member")
        detail = await self.conversation(uid, pid, cid) if cid else None
        if detail and detail["archived"]:
            raise HTTPException(409, "Conversation is archived")
        agent = None
        if detail and detail.get("agent"):
            agent_id = detail["agent"]["id"]
            if managed_agent != agent_id:
                raise HTTPException(409, "Use conversation runs to chat with this managed agent")
            agent = await agents.lookup(self.db, agent_id, uid, available=True)
        custom_system = agents.directive(agent) if agent else None
        values = (await resolve(self.db, uid, pid))["effective"] if not agent else {
            "name": {"value": agent["name"]}
        }
        introduction = None if has_attachment else identity_reply(prompt, values)
        capture = memory.extract(prompt) if not agent else None
        scope = "personal" if pid is None else "project"
        earlier = None
        if introduction is not None:
            answer = await generate((), False, introduction=introduction)
        else:
            history = await self.history(uid, pid, cid=cid, before=before)
            if cid is not None and len(history) == context.RECENT_TURNS:
                earlier = await conversation_summary.prepare(self.db, uid, pid, cid, history[0]["id"],
                                                            revision=before is not None)
            private_notes = await agents.relevant_memory(self.db, agent["id"], uid, prompt) if (
                agent and agent["memory_enabled"]) else ()
            messages = await context.build(self.db, uid, pid, values, prompt, history, model_limit,
                                           document_access=document_access, earlier=earlier.entries if earlier else (),
                                           custom_system=custom_system,
                                           custom_budget=agent["context_tokens"] if agent else None,
                                           private_notes=private_notes)
            answer = await generate(tuple(messages), use_tools)
        policy = await automatic.settings(self.db, uid)
        auto_capture = not agent and policy["enabled"] and before is None and capture is None
        if agent or capture or run_id or auto_capture or (earlier and earlier.advance):
            # Publish context updates only when the transcript commits.
            async with aiosqlite.connect(self.path) as db:
                await db.execute("PRAGMA foreign_keys=ON")
                await db.execute("BEGIN IMMEDIATE")
                if agent:
                    live = await agents.lookup(db, agent["id"], uid, available=True)
                turn_id = await self._save_turn(db, uid, pid, prompt, answer.reply, cid)
                if agent and live["memory_enabled"] and before is None:
                    await agents.remember(db, agent["id"], uid, prompt)
                if capture:
                    await memory.save(db, uid, scope, pid, *capture)
                if auto_capture:
                    await automatic.capture(db, uid, turn_id)
                await conversation_summary.persist(db, cid, earlier)
                if run_id:
                    if finalize:
                        await finalize(db)
                    await db.execute("UPDATE chat_runs SET status='completed', result_turn=? WHERE id=?", (turn_id,run_id))
                await db.commit()
        else:
            await self._save_turn(self.db, uid, pid, prompt, answer.reply, cid)
        return answer

    @staticmethod
    async def _save_turn(db, uid, pid, prompt, reply, cid):
        cursor = await db.execute("""
            INSERT INTO session_turns(author,project_id,prompt,reply,conversation_id)
            SELECT id,?,?,?,? FROM users WHERE id=? AND role!='viewer' AND suspended_at IS NULL AND
            (? IS NULL OR EXISTS (SELECT 1 FROM project_members WHERE user_id=users.id AND project_id=?))
            AND (? IS NULL OR EXISTS (SELECT 1 FROM conversations WHERE id=? AND project_id IS ?
                AND archived=0 AND (project_id IS NOT NULL OR creator=?)))
        """, (pid,prompt,reply,cid,uid,pid,pid,cid,cid,pid,uid))
        if cursor.rowcount != 1:
            raise HTTPException(403, "Session access changed")
        return cursor.lastrowid
