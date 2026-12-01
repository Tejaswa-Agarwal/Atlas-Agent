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


async def retrieve(db, uid, pid, scopes, query, limit, offset=0):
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
    sql = f"""SELECT {COLUMNS} FROM {source}
              WHERE m.scope IN ({','.join(allowed)}) AND {VISIBLE} {search_filter}
              ORDER BY {ordering} LIMIT :limit OFFSET :offset"""
    async with db.execute(sql, params) as cursor:
        names = [col[0] for col in cursor.description]
        return [dict(zip(names, record)) for record in await cursor.fetchall()]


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


async def update(db, uid, item_id, kind, content):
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
