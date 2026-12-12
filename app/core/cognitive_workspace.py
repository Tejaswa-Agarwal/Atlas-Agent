"""Review-only writes to Atlas's data-only, per-agent workspace."""
from uuid import uuid4

from fastapi import HTTPException

from app.core import cognition as brain
from app.core.execution_limits import current_limits
from app.core.tool_policy import tool_policy

MAX_FILES = 40
MAX_PROPOSALS = 256
REVIEW_SECONDS = 86400


async def may_propose(db, config, agent, settings, goal):
    if not (settings.workspace_writes and settings.initiative and goal["workspace_target"]):
        return False
    from app.core.agents import owner_id
    uid = await owner_id(db)
    _, calls = await current_limits(db, uid, None, (agent["turns"], agent["calls"]))
    return calls > 0 and not (await tool_policy(db, config, uid, "owner"))["files.propose"]


async def file(db, aid, name):
    return await brain.one(db, """SELECT name,content,revision,updated_at FROM cognitive_workspace_files
        WHERE agent_id=? AND name=?""", (aid, name))


async def pending(db, gid):
    return await brain.one(db, """SELECT id FROM cognitive_write_proposals WHERE goal_id=? AND status='pending'
        AND expires_at>?""", (gid, brain.now()))


async def create(db, goal, content):
    gid, aid, name = goal["id"], goal["agent_id"], goal["workspace_target"]
    now = brain.now()
    await db.execute("""UPDATE cognitive_write_proposals SET status='expired',decided_at=?
        WHERE goal_id=? AND status='pending' AND expires_at<=?""", (now, gid, now))
    count = await brain.one(db, "SELECT count(*) AS n FROM cognitive_write_proposals WHERE agent_id=?", (aid,))
    if count["n"] >= MAX_PROPOSALS or await pending(db, gid):
        raise ValueError("Workspace review allowance reached")
    original = await file(db, aid, name)
    revision = original["revision"] if original else None
    if revision != goal["workspace_base_revision"]:
        raise ValueError("Workspace file changed before the draft was queued")
    if original and original["content"] == content:
        return None
    if await brain.one(db, """SELECT 1 FROM cognitive_write_proposals WHERE goal_id=? AND name=? AND content=?
        AND original_revision IS ? AND status IN ('declined','conflict')""", (gid, name, content, revision)):
        return None
    key = uuid4().hex
    await db.execute("""INSERT INTO cognitive_write_proposals(id,agent_id,goal_id,name,content,original_content,
        original_revision,status,created_at,expires_at) VALUES(?,?,?,?,?,?,?,'pending',?,?)""",
        (key, aid, gid, name, content, original["content"] if original else None,
         revision, now, now + REVIEW_SECONDS))
    return key


async def proposals(db, aid):
    return await brain.rows(db, """SELECT id,goal_id,name,created_at,expires_at,applied_revision,review_status AS status
        FROM (SELECT id,goal_id,name,created_at,expires_at,applied_revision,rowid,
             CASE WHEN status='pending' AND expires_at<=? THEN 'expired' ELSE status END AS review_status
             FROM cognitive_write_proposals WHERE agent_id=?)
        ORDER BY review_status!='pending',created_at DESC,rowid DESC LIMIT ?""", (brain.now(), aid, MAX_PROPOSALS))


async def proposal(db, aid, pid):
    item = await brain.one(db, """SELECT id,goal_id,name,content,original_content,original_revision,created_at,
        expires_at,applied_revision,decided_at,CASE WHEN status='pending' AND expires_at<=?
        THEN 'expired' ELSE status END AS status FROM cognitive_write_proposals WHERE agent_id=? AND id=?""",
        (brain.now(), aid, pid))
    if item is None:
        raise HTTPException(404, "Write proposal not found")
    return item


async def invalidate(db, aid, gid=None):
    await db.execute("""UPDATE cognitive_write_proposals SET status='cancelled',decided_at=?
        WHERE agent_id=? AND status='pending' AND (? IS NULL OR goal_id=?)""", (brain.now(), aid, gid, gid))


async def resolve(db, config, agent, pid, approve):
    aid = agent["id"]
    item = await proposal(db, aid, pid)
    target = "applied" if approve else "declined"
    if item["status"] == target or (approve and item["status"] == "conflict"):
        return {"status": item["status"], "revision": item["applied_revision"]}
    if item["status"] != "pending":
        raise HTTPException(409, "Proposal expired or already decided")
    gid, name = item["goal_id"], item["name"]
    revision = None
    if approve:
        goal = await brain.one(db, f"""SELECT g.*,p.settings FROM cognitive_goals g
            JOIN cognitive_policies p ON p.agent_id=g.agent_id JOIN agents a ON a.id=g.agent_id
            WHERE g.id=? AND g.agent_id=? AND {brain.ACTIVE} AND {brain.ELIGIBLE}""", (gid, aid))
        if goal is None or goal["workspace_target"] != name:
            raise HTTPException(409, "The agent or its authorized goal is no longer active")
        settings = brain.Settings.model_validate_json(goal["settings"])
        if not await may_propose(db, config, agent, settings, goal):
            raise HTTPException(403, "Workspace write permission was revoked")
        current = await file(db, aid, name)
        if (current["revision"] if current else None) != item["original_revision"]:
            target = "conflict"
        else:
            if not current:
                count = await brain.one(db, "SELECT count(*) AS n FROM cognitive_workspace_files WHERE agent_id=?", (aid,))
                if count["n"] >= MAX_FILES:
                    raise HTTPException(409, "Workspace file limit reached. Remove a file before approving.")
            revision = uuid4().hex
            await db.execute("""INSERT INTO cognitive_workspace_files VALUES(?,?,?,?,?)
                ON CONFLICT(agent_id,name) DO UPDATE SET content=excluded.content,
                revision=excluded.revision,updated_at=excluded.updated_at""",
                (aid, name, item["content"], revision, brain.now()))
    await db.execute("""UPDATE cognitive_write_proposals SET status=?,decided_at=?,applied_revision=?
        WHERE agent_id=? AND id=?""", (target, brain.now(), revision, aid, pid))
    notice = f"Workspace review {target} for {name}."
    # The database decision is observed evidence. Proposed text stays within the workspace/review.
    await brain.evidence(db, gid, "observed", notice)
    await brain.activity(db, aid, gid, "review", notice)
    await db.execute("""UPDATE cognitive_goals SET progress=?,updated_at=?,
        status=CASE WHEN status='active' AND used_steps>=? THEN 'paused' ELSE status END,
        next_run=CASE WHEN status='active' AND used_steps<? THEN ? ELSE NULL END
        WHERE id=? AND agent_id=?""", (notice, brain.now(), brain.MAX_STEPS, brain.MAX_STEPS, brain.now(), gid, aid))
    return {"status": target, "revision": revision}
