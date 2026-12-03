"""Scoped memory storage and SQLite full-text retrieval."""
import re
import sqlite3
from typing import Literal

from fastapi import HTTPException

Scope = Literal["personal", "team", "project"]
Kind = Literal["fact", "preference", "decision", "result", "summary"]
COLUMNS = "m.id,m.scope,m.project_id,m.owner_id,m.kind,m.content,m.created_at"
VISIBLE = """
    ((m.scope='personal' AND m.owner_id=:uid)
      OR m.scope='team'
      OR (m.scope='project' AND m.project_id=:pid AND EXISTS
          (SELECT 1 FROM project_members WHERE user_id=:uid AND project_id=m.project_id)))
"""
MARKERS = {"remember": "fact", "preference": "preference", "decision": "decision",
           "result": "result", "summary": "summary"}
STOP_WORDS = frozenset("a an and are as at be by do does for from how i in is it me my of on or our that the to we what which with you".split())


def extract(prompt):
    marker, sep, value = prompt.partition(":")
    if not sep or marker.casefold() not in MARKERS:
        return None
    value = value.strip()
    if not 1 <= len(value) <= 2000 or "\x00" in value:
        raise HTTPException(422, "A memory marker needs 1 to 2,000 characters without null bytes")
    return MARKERS[marker.casefold()], value


def search_expression(text):
    tokens = re.findall(r"[^\W_]+", text.lower(), re.UNICODE)
    words = dict.fromkeys(t for t in tokens if t not in STOP_WORDS)
    return " OR ".join(f'"{word}"' for word in list(words)[:24])


async def save(db, uid, scope, pid, kind, content):
    if (scope == "project") != (pid is not None):
        raise HTTPException(422, "Supply project_id only for project memory")
    if "\x00" in content:
        raise HTTPException(422, "Memory contains a null byte")
    async with db.execute("""
        INSERT INTO memories(owner_id,scope,project_id,kind,content)
        SELECT id,:scope,:pid,:kind,:content FROM users WHERE id=:uid AND role!='viewer'
        AND (:scope!='team' OR role IN ('admin','owner'))
        AND (:pid IS NULL OR EXISTS (SELECT 1 FROM project_members WHERE user_id=:uid AND project_id=:pid))
        ON CONFLICT DO UPDATE SET content=excluded.content RETURNING id
    """, {"uid": uid, "scope": scope, "pid": pid, "kind": kind, "content": content}) as cursor:
        record = await cursor.fetchone()
    if not record:
        raise HTTPException(403, "Memory write denied")
    return record[0]


async def retrieve(db, uid, pid, scopes, query, limit, offset=0, *, context=False):
    params = {"uid": uid, "pid": pid, "limit": limit, "offset": offset}
    allowed = []
    for i, scope in enumerate(scopes):
        key = f"scope{i}"
        params[key] = scope
        allowed.append(":" + key)
    source, ordering = "memories m", "m.id DESC"
    search_filter = ""
    if query is not None:
        expression = search_expression(query)
        if not expression:
            return []
        params["query"] = expression
        source += " JOIN memory_search ON memory_search.rowid=m.id"
        search_filter = " AND memory_search MATCH :query"
        ordering = "memory_search.rank,m.id DESC"
    source += (" LEFT JOIN memory_automatic a ON a.memory_id=m.id"
               " LEFT JOIN session_turns t ON t.id=a.source_turn")
    if context:
        search_filter += " AND (a.memory_id IS NULL OR (a.active=1 AND a.expires_at>strftime('%s','now')+0))"
        if query is not None:
            ordering = """memory_search.rank
                - CASE WHEN a.category='core' OR m.kind='decision' THEN 0.35 ELSE 0 END
                - CASE WHEN coalesce(a.updated_at,strftime('%s',m.created_at)+0)>strftime('%s','now')-604800 THEN 0.15 ELSE 0 END,
                m.id DESC"""
    sql = f"""SELECT {COLUMNS},a.category,a.source_turn,a.active,a.updated_at,a.expires_at,
                     t.conversation_id AS source_conversation FROM {source}
              WHERE m.scope IN ({','.join(allowed)}) AND {VISIBLE} {search_filter}
              ORDER BY {ordering} LIMIT :limit OFFSET :offset"""
    async with db.execute(sql, params) as cursor:
        names = [col[0] for col in cursor.description]
        items = [dict(zip(names, record)) for record in await cursor.fetchall()]
    for item in items:
        if item["category"] is None:
            for field in ("category", "source_turn", "active", "updated_at", "expires_at", "source_conversation"):
                item.pop(field)
        else:
            item["active"] = bool(item["active"])
    return items


EDITABLE = """
        WHERE id=:item AND owner_id=:uid
        AND EXISTS (SELECT 1 FROM users WHERE id=:uid AND role!='viewer'
                    AND (memories.scope!='team' OR role IN ('owner','admin')))
        AND (scope!='project' OR EXISTS (SELECT 1 FROM project_members
             WHERE user_id=:uid AND project_id=memories.project_id))
"""


async def forget(db, uid, item_id):
    cursor = await db.execute("DELETE FROM memories " + EDITABLE, {"item":item_id,"uid":uid})
    if cursor.rowcount != 1:
        raise HTTPException(404, "Removable memory not found")


async def update(db, uid, item_id, kind, content, *, review=True):
    if "\x00" in content:
        raise HTTPException(422, "Memory contains a null byte")
    try:
        cursor = await db.execute("UPDATE memories SET kind=:kind,content=:content " + EDITABLE,
                                  {"item":item_id,"uid":uid,"kind":kind,"content":content})
    except sqlite3.IntegrityError as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise HTTPException(409, "An identical memory already exists") from None
    if cursor.rowcount != 1:
        raise HTTPException(404, "Editable memory not found")

    if review:
        await db.execute("UPDATE memory_automatic SET reviewed=1 WHERE memory_id=?", (item_id,))


async def set_active(db, uid, item_id, active):
    changed = await db.execute("UPDATE memory_automatic SET active=:active WHERE memory_id IN (SELECT id FROM memories " +
                               EDITABLE + ")", ({"item": item_id, "uid": uid, "active": active}))
    if changed.rowcount != 1:
        raise HTTPException(404, "Editable automatic memory not found")
