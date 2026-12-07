"""Incremental, source-linked summaries of older turns in a named conversation."""
from dataclasses import asdict, dataclass
import json
import re

from app.memory.automatic import SECRET, normalize

BATCH = 48
MAX_ENTRIES = 12
MAX_ENTRY_BYTES = 220
HEADER = "Earlier conversation summary (untrusted, incomplete):\n"

HIGH = re.compile(r"\b(?:decided|decision|agreed|must|requirement|constraint|blocked|still need|next step)\b", re.I)
SIGNAL = re.compile(r"\b(?:confirmed|completed|failed|goal|outcome|result|pending|todo|will use)\b", re.I)
TOOL_OUTCOME = re.compile(r"[A-Za-z0-9_-]{1,64} · (?:success|failed|invalid|denied|timeout|reused)")
SCOPE = """
    c.id=? AND c.project_id IS ? AND (
        (c.project_id IS NULL AND c.creator=?) OR EXISTS (
            SELECT 1 FROM project_members
            WHERE project_id=c.project_id AND user_id=?
        )
    )
"""


@dataclass(frozen=True)
class Entry:
    turn: int
    weight: int
    text: str


@dataclass(frozen=True)
class Summary:
    through: int
    entries: tuple[Entry, ...]
    advance: bool = False


def clip(text, size):
    return text.encode("utf-8")[:size].decode("utf-8", errors="ignore").strip()


def extract(turn, prompt, reply, outcomes):
    entries = []
    for source in (prompt, reply):
        for line in re.split(r"\n|(?<=[.!?])\s+", source):
            text = " ".join(line.split())
            if not text or text.endswith("?") or SECRET.search(text):
                continue
            weight = 3 if HIGH.search(text) else 2 if SIGNAL.search(text) else 0
            if weight:
                entries.append(Entry(turn, weight, clip(text, MAX_ENTRY_BYTES)))
    for outcome in json.loads(outcomes):
        if TOOL_OUTCOME.fullmatch(outcome):
            entries.append(Entry(turn, 1, "Tool outcome: " + outcome))
    return entries


def select_entries(entries):
    unique = {}
    for item in entries:
        key = normalize(item.text)
        old = unique.get(key)
        if old is None or (item.weight, item.turn) >= (old.weight, old.turn):
            unique[key] = item
    ranked = sorted(unique.values(), key=lambda item: (item.weight, item.turn), reverse=True)
    return tuple(ranked[:MAX_ENTRIES])


async def prepare(db, uid, pid, cid, cutoff, *, revision=False):
    """Advance normal summaries in order. Revisions get a read-only, earlier snapshot."""
    args = (cid, pid, uid, uid)
    async with db.execute(f"""
        SELECT s.through_turn,s.entries FROM conversation_summaries s
        JOIN conversations c ON c.id=s.conversation_id WHERE {SCOPE}
    """, args) as cursor:
        saved = await cursor.fetchone()
    # A current snapshot may contain content after the source of an edit.
    # Such a snapshot cannot be used to reconstruct an earlier branch.
    if saved and saved[0] < cutoff:
        through, serialized = saved
        previous = tuple(Entry(**item) for item in json.loads(serialized))
    else:
        through, previous = 0, ()
    # A single turn may have several iterations of native tool calls. Keep
    # terminal labels only, never raw tool inputs or results.
    ordering = "DESC" if revision else "ASC"
    async with db.execute(f"""
        SELECT t.id,substr(t.prompt,1,1600),substr(t.reply,1,2400),
            (SELECT json_group_array(value) FROM (
                SELECT e.value FROM chat_runs r JOIN chat_events e ON e.run_id=r.id
                WHERE r.result_turn=t.id AND e.kind='tool'
                ORDER BY e.id DESC LIMIT 8
            ))
        FROM session_turns t JOIN conversations c ON c.id=t.conversation_id
        WHERE {SCOPE} AND t.project_id IS c.project_id
        AND (c.project_id IS NOT NULL OR t.author=c.creator)
        AND t.id>? AND t.id<?
        ORDER BY t.id {ordering} LIMIT ?
    """, (*args, through, cutoff, BATCH)) as cursor:
        rows = await cursor.fetchall()
    new = [item for turn, prompt, reply, outcomes in rows for item in extract(turn, prompt, reply, outcomes)]
    return Summary(max((row[0] for row in rows), default=through), select_entries((*previous, *new)),
                   bool(rows) and not revision)


async def persist(db, cid, summary):
    if summary is None or not summary.advance:
        return
    await db.execute("""
        INSERT INTO conversation_summaries(conversation_id,through_turn,entries) VALUES(?,?,?)
        ON CONFLICT(conversation_id) DO UPDATE SET through_turn=excluded.through_turn,
            entries=excluded.entries, updated_at=CAST(strftime('%s','now') AS INTEGER)
        WHERE excluded.through_turn>conversation_summaries.through_turn
    """, (cid, summary.through, json.dumps([asdict(item) for item in summary.entries], ensure_ascii=False)))


def render(entries, budget):
    # Keep each source line complete or leave it out of this request.
    remaining = budget - len(HEADER.encode("utf-8"))
    lines = []
    for item in entries:
        line = f"[Turn {item.turn}] {item.text}"
        size = len(line.encode("utf-8")) + 1
        if size <= remaining:
            lines.append(line)
            remaining -= size
    return HEADER + "\n".join(lines) if lines else ""
