"""Conservative, local extraction from completed user turns."""
import re
import time
import unicodedata
from dataclasses import dataclass

from app.memory import store

DEFAULTS = {"enabled": False, "frequency": 1, "context_tokens": 16000, "max_memories": 4, "retention_days": 90}
SECRET = re.compile(
    r"\b(?:pass(?:word|phrase)|secret|credentials?|api[\s_-]*keys?|token|bearer|private[\s_-]*key|"
    r"recovery code|seed phrase|otp|pin code)\b|"
    r"\b(?:sk[-_]|gh[pousr]_|xox[baprs]-|AKIA)[a-z0-9_-]+|"
    r"[a-z\d_=-]{28,}|(?:https?|ssh)://\S+|\b\S+@\S+\.\w+", re.I,
)
TEMPORARY = re.compile(r"\b(?:just this once|today only|right now|for now|temporarily|this time only)\b", re.I)

# Match statements, leaving free-form messages, quotations and questions in conversation history.
RULES = (
    (r"my (?:preferred|default) ([\w -]{1,40}) is (.+)", "preference", "user", "preference", True),
    (r"i prefer (.+?) for ([\w -]{1,40})", "preference", "user", "preference_for", True),
    (r"i prefer (.+)", "preference", "user", "preference", False),
    (r"my (name|timezone|language|role) is (.+)", "fact", "core", "fact", True),
    (r"my (?:long[- ]term )?goal is (.+)", "fact", "core", "goal", False),
    (r"i (?:still need to|need to finish|am working on) (.+)", "fact", "task", "task", False),
    (r"(?:we decided to|our decision is to) (.+)", "decision", "project", "decision", False),
    (r"our project (?:uses|is called) (.+)", "fact", "project", "project", False),
    (r"we (?:still need to|need to finish|are working on) (.+)", "fact", "task", "project_task", False),
    (r"(?:we shipped|we completed|i completed) (.+)", "result", "daily", "result", False),
)


@dataclass(frozen=True)
class Candidate:
    kind: str
    category: str
    key: str
    text: str


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split()).rstrip(".!")


def extract(text, project):
    for segment in re.split(r"\n|(?<=[.!?])\s+", text)[:8]:
        line = segment.strip()
        if (not 8 <= len(line) <= 320 or "?" in line or SECRET.search(line)
                or TEMPORARY.search(line) or any(ord(char) < 32 for char in line)):
            continue
        for pattern, kind, category, prefix, replaceable in RULES:
            match = re.fullmatch(pattern, line.rstrip(".!"), re.I)
            if match is None:
                continue
            if project and prefix not in {"decision", "project", "project_task", "result"}:
                break
            if project and line.casefold().startswith("i "):
                break
            key = match[2 if prefix == "preference_for" else 1] if replaceable or category in {"task", "daily"} else line
            yield Candidate(kind, category, prefix + ":" + normalize(key), line)
            break


async def settings(db, uid):
    async with db.execute("SELECT enabled,frequency,context_tokens,max_memories,retention_days "
                          "FROM memory_preferences WHERE user_id=?", (uid,)) as cursor:
        record = await cursor.fetchone()
    if record is None:
        return DEFAULTS.copy()
    return dict(zip(DEFAULTS, (bool(record[0]), *record[1:]), strict=True))


async def capture(db, uid, turn_id):
    async with db.execute("""UPDATE memory_preferences SET turns=turns+1
        WHERE user_id=? AND enabled=1 RETURNING turns,frequency,retention_days""", (uid,)) as cursor:
        policy = await cursor.fetchone()
    if not policy:
        return
    await db.execute("INSERT INTO memory_pending(turn_id,user_id) VALUES(?,?)", (turn_id, uid))
    if policy[0] % policy[1]:
        return
    async with db.execute("""SELECT t.id,t.project_id,t.prompt FROM memory_pending p JOIN session_turns t ON t.id=p.turn_id
        WHERE p.user_id=? AND t.author=? AND (t.project_id IS NULL OR EXISTS
            (SELECT 1 FROM project_members WHERE user_id=? AND project_id=t.project_id))
        ORDER BY t.id""", (uid, uid, uid)) as cursor:
        turns = await cursor.fetchall()
    for source_id, pid, text in turns:
        for item in list(extract(text, pid is not None))[:3]:
            await consolidate(db, uid, pid, source_id, item, policy[2])
    await db.execute("DELETE FROM memory_pending WHERE user_id=?", (uid,))


async def consolidate(db, uid, pid, turn_id, item, days):
    now = int(time.time())
    scope = "personal" if pid is None else "project"
    if item.category == "daily":
        task_prefix = "task:" if pid is None else "project_task:"
        await db.execute("""UPDATE memory_automatic SET active=0 WHERE source_key=? AND memory_id IN
            (SELECT id FROM memories WHERE owner_id=? AND scope=? AND project_id IS ?)""",
            (task_prefix + item.key.removeprefix("result:"), uid, scope, pid))
    async with db.execute("""SELECT m.id,m.content,a.reviewed,a.active FROM memories m
        JOIN memory_automatic a ON a.memory_id=m.id
        WHERE m.owner_id=? AND m.scope=? AND m.project_id IS ? AND a.source_key=? LIMIT 1""",
        (uid, scope, pid, item.key)) as cursor:
        old = await cursor.fetchone()
    if old:
        mid, content, reviewed, active = old
        if reviewed or not active:
            return
    # Respect existing manual notes and protect their metadata and wording.
    async with db.execute("""SELECT id FROM memories WHERE owner_id=? AND scope=? AND project_id IS ?
        AND kind=? AND lower(trim(content, ' .!'))=lower(trim(?, ' .!')) AND id IS NOT ? LIMIT 1""",
        (uid, scope, pid, item.kind, item.text, old[0] if old else None)) as cursor:
        duplicate = await cursor.fetchone()
    if duplicate:
        if old:
            await db.execute("DELETE FROM memories WHERE id=?", (old[0],))
        return
    if old:
        if normalize(content) != normalize(item.text):
            await store.update(db, uid, mid, item.kind, item.text, review=False)
        await db.execute("""UPDATE memory_automatic SET source_turn=?,updated_at=?,expires_at=? WHERE memory_id=?""",
                         (turn_id, now, now + days * 86400, mid))
    else:
        mid = await store.save(db, uid, scope, pid, item.kind, item.text)
        await db.execute("""INSERT INTO memory_automatic(memory_id,source_turn,source_key,category,updated_at,expires_at)
                            VALUES(?,?,?,?,?,?)""", (mid, turn_id, item.key, item.category, now, now + days * 86400))


async def prune(db):
    await db.execute("""DELETE FROM memories WHERE id IN (
        SELECT memory_id FROM memory_automatic WHERE expires_at<=? ORDER BY expires_at LIMIT 100
    )""", (int(time.time()),))
