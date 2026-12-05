"""Bounded cognitive decisions and durable state shared by the worker and owner API."""
from contextlib import asynccontextmanager
from datetime import date
import json
import re
import time
from typing import Literal

import aiosqlite
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.memory.automatic import SECRET
from app.memory.store import STOP_WORDS

MAX_STEPS = 8
MAX_GOALS = 48
MAX_EVIDENCE = 24
MAX_ACTIVITY = 120
ACTIVE = """p.mode='active' AND a.paused=0 AND a.archived=0 AND a.deleted=0"""
ELIGIBLE = """g.status='active' AND (g.parent_id IS NULL OR EXISTS (
    SELECT 1 FROM cognitive_goals parent WHERE parent.id=g.parent_id AND parent.status='active'
)) AND (
    g.depends_on IS NULL OR EXISTS (SELECT 1 FROM cognitive_goals d WHERE d.id=g.depends_on AND d.status='complete')
)"""
SELF_DIRECTED = """a.experimental=1 AND a.published=0 AND json_extract(p.settings,'$.self_goals')=1"""


class InferenceTier(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    output_tokens: int | None = Field(default=None, ge=1, le=32_768)
    thinking: Literal["provider", "off", "on"] = "provider"
    reasoning_budget: int | None = Field(default=None, ge=1, le=32_768)
    attempt_seconds: int | None = Field(default=None, ge=1, le=120)
    deadline_seconds: int = Field(default=45, ge=1, le=600)

    @model_validator(mode="after")
    def validate_reasoning(self):
        if self.reasoning_budget is not None and self.thinking != "on":
            raise ValueError("Enable thinking to set a reasoning budget")
        return self


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    curiosity: int = Field(default=40, ge=0, le=100)
    initiative: int = Field(default=50, ge=0, le=100)
    task_motivation: int = Field(default=60, ge=0, le=100)
    confidence_prior: int = Field(default=20, ge=0, le=100)
    reflection: int = Field(default=50, ge=0, le=100)
    idle_seconds: int = Field(default=60, ge=15, le=3600)
    attempts_per_day: int = Field(default=12, ge=1, le=48)
    lightweight: InferenceTier = Field(default_factory=lambda: InferenceTier(thinking="off"))
    primary: InferenceTier = Field(default_factory=InferenceTier)
    advanced: InferenceTier = Field(default_factory=InferenceTier)
    light_route: list[str] = Field(default_factory=list, max_length=2)
    advanced_route: list[str] = Field(default_factory=list, max_length=2)
    workspace_writes: bool = False
    observe_jobs: bool = False
    notify_discord: bool = False
    self_goals: bool = False
    independent_notes: bool = False
    autonomous_research: bool = False
    learn_from_evidence: bool = False
    research_topics: list[str] = Field(default_factory=list, max_length=8)
    research_per_day: int = Field(default=3, ge=1, le=10)

    @model_validator(mode="after")
    def validate_topics(self):
        self.research_topics = list(dict.fromkeys(topic.strip() for topic in self.research_topics if topic.strip()))
        if any(len(topic) > 160 or SECRET.search(topic) or any(ord(char) < 32 for char in topic)
               for topic in self.research_topics):
            raise ValueError("Use short research topics without credentials")
        return self


class WorkspaceDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    content: str = Field(min_length=1, max_length=1200)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    action: Literal["wait", "finish", "reflect", "observe_time", "calculate_date", "delegate", "propose_file",
                    "select_goal", "research", "write_note", "read_note"]
    summary: str = Field(min_length=1, max_length=500)
    start: str | None = None
    days: int | None = Field(default=None, ge=-3650, le=3650)
    subgoal: str | None = Field(default=None, min_length=1, max_length=300)
    criterion: str | None = Field(default=None, min_length=1, max_length=300)
    draft: WorkspaceDraft | None = None
    topic: str | None = Field(default=None, min_length=1, max_length=160)
    note: Literal["journal", "research"] | None = None

    @model_validator(mode="after")
    def validate_action(self):
        if (self.action in ("propose_file", "write_note")) != (self.draft is not None):
            raise ValueError("Unexpected draft")
        if (self.action in ("write_note", "read_note")) != (self.note is not None):
            raise ValueError("Unexpected note type")
        if (self.action == "select_goal") != (self.topic is not None):
            raise ValueError("An independent goal needs an approved topic")
        if self.draft and SECRET.search(self.draft.content):
            raise ValueError("Draft appears to contain sensitive data")
        if any(SECRET.search(value) for value in (self.summary, self.subgoal or "", self.criterion or "", self.topic or "")):
            raise ValueError("Decision appears to contain sensitive data")
        if self.action == "calculate_date":
            if self.start is None or len(self.start) != 10 or self.days is None:
                raise ValueError("Calendar calculation needs an ISO date and a day offset")
            date.fromisoformat(self.start)
        elif self.start is not None or self.days is not None:
            raise ValueError("Unexpected calendar arguments")
        if self.action in ("delegate", "select_goal"):
            if not self.subgoal or not self.criterion:
                raise ValueError("A subgoal needs a completion criterion")
        elif self.subgoal is not None or self.criterion is not None:
            raise ValueError("Unexpected subgoal arguments")
        return self


class Deferred(Exception):
    def __init__(self, reason, seconds):
        self.reason = reason
        self.seconds = seconds


def matches_topic(topic, objective):
    def terms(value):
        return {word.removesuffix("s") for word in re.findall(r"[^\W_]+", value.casefold()) if word not in STOP_WORDS}
    return bool(terms(topic) & terms(objective))


def now():
    return int(time.time())


@asynccontextmanager
async def transaction(path):
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys=ON")
        await db.execute("BEGIN IMMEDIATE")
        yield db
        await db.commit()


async def rows(db, query, values=()):
    async with db.execute(query, values) as cursor:
        fields = [c[0] for c in cursor.description]
        return [dict(zip(fields, row)) for row in await cursor.fetchall()]


async def one(db, query, values=()):
    data = await rows(db, query, values)
    return data[0] if data else None


async def evidence(db, goal_id, kind, content):
    cursor = await db.execute("""INSERT INTO cognitive_evidence(goal_id,kind,content,created_at)
        VALUES(?,?,?,?) ON CONFLICT DO NOTHING""", (goal_id, kind, content, now()))
    if cursor.rowcount:
        await db.execute("""DELETE FROM cognitive_evidence WHERE goal_id=? AND id NOT IN (
            SELECT id FROM cognitive_evidence WHERE goal_id=? ORDER BY id DESC LIMIT ?
        )""", (goal_id, goal_id, MAX_EVIDENCE))
    return bool(cursor.rowcount)


async def activity(db, aid, gid, phase, summary, provider=None, model=None):
    await db.execute("""INSERT INTO cognitive_activity(agent_id,goal_id,phase,summary,provider,model,created_at)
        VALUES(?,?,?,?,?,?,?)""", (aid, gid, phase, summary, provider, model, now()))
    await db.execute("""DELETE FROM cognitive_activity WHERE agent_id=? AND id NOT IN (
        SELECT id FROM cognitive_activity WHERE agent_id=? ORDER BY id DESC LIMIT ?
    )""", (aid, aid, MAX_ACTIVITY))


def motivations(settings, history, goal):
    observed = sum(entry["kind"] in ("observed", "job") for entry in history)
    inferred = sum(entry["kind"] == "inferred" for entry in history)
    return {
        "curiosity": min(100, settings.curiosity + sum(entry["kind"] == "owner" for entry in history) * 5),
        "initiative": max(0, settings.initiative - goal["failures"] * 20) if goal else 0,
        "task_motivation": min(100, settings.task_motivation + goal["priority"] * 4) if goal else 0,
        "reflection_need": min(100, settings.reflection + inferred * 8),
        "knowledge_confidence": round((settings.confidence_prior + 100 * observed) / (1 + observed + inferred)),
    }


async def current(db, goal):
    return await one(db, f"""SELECT g.*,p.settings FROM cognitive_goals g
        JOIN cognitive_policies p ON p.agent_id=g.agent_id JOIN agents a ON a.id=g.agent_id
        WHERE g.id=? AND g.lease=? AND {ACTIVE} AND {ELIGIBLE}
          AND (g.origin='owner' OR ({SELF_DIRECTED}))""", (goal["id"], goal["lease"]))


async def wake(db, gid):
    await db.execute("""UPDATE cognitive_goals SET next_run=?,pending=NULL,lease=NULL,failures=0,updated_at=?,
        recovery=NULL,no_progress=0,last_action=NULL
        WHERE id=? AND status='active' AND used_steps<?""", (now(), now(), gid, MAX_STEPS))


async def observe_job(db, aid, jid, status):
    """Admit only a scoped terminal status from the existing managed job worker."""
    candidates = await rows(db, f"""SELECT g.id FROM cognitive_goals g
        JOIN cognitive_policies p ON p.agent_id=g.agent_id JOIN agents a ON a.id=g.agent_id
        WHERE g.agent_id=? AND g.parent_id IS NULL AND {ACTIVE} AND {ELIGIBLE}
        AND g.used_steps<? AND json_extract(p.settings,'$.observe_jobs')=1""", (aid, MAX_STEPS))
    for goal in candidates:
        previous = await one(db, """SELECT content FROM cognitive_evidence WHERE goal_id=? AND kind='job'
            ORDER BY id DESC LIMIT 1""", (goal["id"],))
        if previous and previous["content"].endswith(f"status {status}."):
            continue
        if await evidence(db, goal["id"], "job", f"Managed job {jid} finished with status {status}."):
            await wake(db, goal["id"])
            await activity(db, aid, goal["id"], "observe", "Received managed job status.")


async def recall(db, goal):
    """Rank a bounded set of past observations belonging to this agent's cognitive state."""
    def words(text):
        return set(re.findall(r"[^\W_]+", text.casefold())) - STOP_WORDS

    terms = words(goal["objective"] + " " + goal["criterion"])
    candidates = await rows(db, """SELECT e.kind,e.content FROM cognitive_goals g
        JOIN cognitive_evidence e ON e.goal_id=g.id WHERE g.agent_id=? AND g.id<>?
        AND g.status='complete' AND e.kind IN ('observed','inferred')
        ORDER BY e.id DESC LIMIT 64""", (goal["agent_id"], goal["id"]))
    ranked = [(len(terms & words(e["content"])), e) for e in candidates]
    return [e for score, e in sorted(ranked, key=lambda item: item[0], reverse=True)[:3] if score]
