"""Private experimental goals, evidence and data-only workspace actions."""
import json
from urllib.parse import urlsplit
from uuid import uuid4

from app.core import cognition as brain, cognitive_workspace as workspace
from app.core.execution_limits import current_limits
from app.core.tool_policy import tool_policy
from app.memory.context import clip
from app.tools import integrations


def experimental(agent):
    return agent["experimental"] and not agent["published"]


def note_name(goal, kind):
    return f"agent-{kind}-{goal['id']}.md"


async def schedule_planner(db, agent, settings):
    if not experimental(agent) or not settings.self_goals:
        return
    timestamp = brain.now()
    await db.execute("""INSERT INTO cognitive_goals(id,agent_id,origin,objective,criterion,priority,status,next_run,updated_at)
        VALUES(?,?,'planner','Choose a useful independent goal','Select a new approved topic with a deliverable',0,'active',?,?)
        ON CONFLICT(agent_id) WHERE origin='planner' DO UPDATE SET status='active',
        lease=NULL,pending=NULL,next_run=excluded.next_run,failures=0,recovery=NULL,progress=''""",
        (uuid4().hex, agent["id"], timestamp, timestamp))


async def unused_topics(db, aid, settings):
    attempted = await brain.rows(db, "SELECT topic FROM cognitive_topics WHERE agent_id=?", (aid,))
    known = {item["topic"].casefold() for item in attempted}
    return [topic for topic in settings.research_topics if topic.casefold() not in known]


async def capabilities(state, db, agent, settings):
    if not experimental(agent) or not settings.initiative:
        return set()
    from app.core.agents import owner_id
    uid = await owner_id(db)
    _, calls = await current_limits(db, uid, None, (agent["turns"], agent["calls"]))
    reasons = await tool_policy(db, state.settings, uid, "owner") if calls else {}
    grants = {grant for grant, sources in reasons.items() if not sources}
    actions = set()
    if settings.autonomous_research and state.settings.search_url and "web.search" in grants:
        actions.add("research")
    if settings.independent_notes and "files.propose" in grants:
        actions.add("write_note")
    if settings.independent_notes and "files.read" in grants:
        actions.add("read_note")
    return actions


async def create_goal(db, goal, decision, settings):
    aid, topic = goal["agent_id"], decision.topic
    topics = await unused_topics(db, aid, settings)
    count = await brain.one(db, "SELECT count(*) AS n FROM cognitive_goals WHERE agent_id=? AND origin!='planner'", (aid,))
    if topic not in topics or count["n"] >= brain.MAX_GOALS:
        return "Exploration paused because no new approved topic or goal slot is available."
    # The approved topic is the authority for the research query. Keep that
    # scope explicit even when the model expresses the objective with synonyms.
    objective = decision.subgoal if brain.matches_topic(topic, decision.subgoal) else f"{topic}: {decision.subgoal}"[:360]
    duplicate = await brain.one(db, """SELECT 1 FROM cognitive_goals WHERE agent_id=? AND origin!='planner'
        AND lower(trim(objective)) IN (lower(trim(?)),lower(trim(?)))""", (aid, objective, decision.subgoal))
    if duplicate:
        return "Exploration paused because the proposed objective was repetitive."
    key = uuid4().hex
    timestamp = brain.now()
    await db.execute("INSERT INTO cognitive_topics(agent_id,topic) VALUES(?,?)", (aid, topic))
    await db.execute("""INSERT INTO cognitive_goals(id,agent_id,origin,topic,objective,criterion,priority,status,next_run,updated_at)
        VALUES(?,?,'autonomous',?,?,?,2,'active',?,?)""",
        (key, aid, topic, objective, decision.criterion, timestamp, timestamp))
    await brain.activity(db, aid, key, "plan", "Agent selected an unused approved topic and created a primary goal.")
    return None


async def research(state, goal, settings):
    # The connector URL and exact search terms come from installation/owner policy.
    # Search result URLs are recorded as provenance and never fetched by the worker.
    topic = goal["topic"]
    if topic not in settings.research_topics:
        raise ValueError("The topic is no longer approved")
    async with brain.transaction(state.settings.database) as db:
        if not await brain.current(db, goal):
            raise brain.Deferred("Goal or agent paused.", None)
        agent = await brain.one(db, "SELECT * FROM agents WHERE id=?", (goal["agent_id"],))
        if "research" not in await capabilities(state, db, agent, settings):
            raise brain.Deferred("Autonomous research permission was revoked.", None)
        day = brain.now() // 86400
        budget = await db.execute("""INSERT INTO cognitive_research_usage(agent_id,day,requests) VALUES(?,?,1)
            ON CONFLICT(agent_id,day) DO UPDATE SET requests=requests+1 WHERE requests<?""",
            (goal["agent_id"], day, settings.research_per_day))
        if not budget.rowcount:
            raise brain.Deferred("Daily autonomous research allowance reached.", 86400 - brain.now() % 86400 + 2)
        await db.execute("DELETE FROM cognitive_research_usage WHERE day<?", (day - 30,))
    results = json.loads(await integrations.search(state.tool_client, state.settings.search_url,
                                                   integrations.Search(query=topic)))
    sources = []
    for result in results:
        parsed = urlsplit(result["url"])
        if not parsed.hostname or parsed.username or parsed.password or brain.SECRET.search(parsed.path):
            continue
        sources.append({
            "url": parsed._replace(query="", fragment="").geturl(),
            "title": "" if brain.SECRET.search(result["title"]) else result["title"],
            "snippet": "" if brain.SECRET.search(result["snippet"]) else result["snippet"],
        })
        if len(sources) == 3:
            break
    return sources


async def inputs(db, goal, allowed):
    aid = goal["agent_id"]
    notes = {}
    if "read_note" in allowed or "write_note" in allowed:
        for kind in ("research", "journal"):
            if item := await workspace.file(db, aid, note_name(goal, kind)):
                notes[kind] = {"revision": item["revision"]}
    discovery = await brain.one(db, "SELECT sources FROM cognitive_discoveries WHERE goal_id=?", (goal["id"],))
    sources = json.loads(discovery["sources"]) if discovery else []
    return notes, [{"title": clip(source["title"], 80), "snippet": clip(source["snippet"], 110)}
                   for source in sources[:3]]


async def write_note(db, goal, decision, expected_revision):
    aid, gid = goal["agent_id"], goal["id"]
    name = note_name(goal, decision.note)
    current = await workspace.file(db, aid, name)
    if (current["revision"] if current else None) != expected_revision:
        raise ValueError("The note was edited after the decision was made")
    content = decision.draft.content
    if decision.note == "research":
        discovery = await brain.one(db, "SELECT sources FROM cognitive_discoveries WHERE goal_id=?", (gid,))
        sources = json.loads(discovery["sources"]) if discovery else []
        if sources:
            content += "\n\nSources recorded by Atlas\n" + "\n".join(f"- {item['url']}" for item in sources)
    if current and current["content"] == content:
        return None
    if current and goal["last_action"] == "write_note":
        return None
    if current is None:
        count = await brain.one(db, "SELECT count(*) AS n FROM cognitive_workspace_files WHERE agent_id=?", (aid,))
        if count["n"] >= workspace.MAX_FILES:
            raise brain.Deferred("Agent workspace is full. Remove a document to continue.", None)
    revision = uuid4().hex
    await db.execute("""INSERT INTO cognitive_workspace_files(agent_id,name,content,revision,updated_at) VALUES(?,?,?,?,?)
        ON CONFLICT(agent_id,name) DO UPDATE SET content=excluded.content,
        revision=excluded.revision,updated_at=excluded.updated_at""",
        (aid, name, content, revision, brain.now()))
    observation = f"Saved {decision.note} note {name}."
    await brain.evidence(db, gid, "observed", observation)
    return observation
