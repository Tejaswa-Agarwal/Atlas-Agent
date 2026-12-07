import asyncio
import json
import sqlite3
import time

from fastapi.testclient import TestClient
import httpx
from pydantic import SecretStr
import pytest

from app.config import ProviderConfig, Settings
from app.main import create_app
from test_managed_agents import account, create, publish
from test_chat_runs import provider


def path(aid):
    return f"/v1/agents/manage/{aid}/cognition"


def set_mode(client, base, mode):
    return client.put(base + "/mode", json={"mode": mode, "confirm": True}).raise_for_status()


def goal(client, base, objective="Find the release date", **fields):
    return client.post(base + "/goals", json={"objective": objective, "criterion": "Document supporting evidence.",
                                              "confirm": True, **fields}).raise_for_status().json()["id"]


def current(client, base):
    return client.get(base).raise_for_status().json()


def until(client, base, condition, timeout=7):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        result = current(client, base)
        if condition(result):
            return result
        time.sleep(.025)
    pytest.fail(str(result))


def result(action, summary, **arguments):
    value = json.dumps({"action": action, "summary": summary, **arguments})
    return httpx.Response(200, json={"choices": [{"message": {"content": value}}]})


def test_idle_event_dedup_budget_fallback_and_permissions(team):
    c, db = team
    member_id, member = account(c, "member")
    _, admin = account(c, "admin")
    payloads = []

    def decide(request):
        payloads.append(json.loads(request.content))
        reply = result("wait", "Waiting for release evidence.").json()
        reply["usage"] = {"prompt_tokens": 130, "completion_tokens": 14}
        return httpx.Response(200, json=reply)

    c.app.state.router.providers = [
        asyncio.run(provider("limited", lambda _: httpx.Response(429))),
        asyncio.run(provider("working", decide)),
    ]
    aid = create(c, routes=[["limited", "free"], ["working", "free"]])
    other = create(c, name="Private other")
    publish(c, aid, "public")
    base = path(aid)
    different = path(other)
    for headers in (admin, member):
        assert c.get(base, headers=headers).status_code == 403
        assert c.put(base + "/mode", headers=headers, json={"mode":"active","confirm":True}).status_code == 403
        assert c.post(base + "/goals", headers=headers, json={"objective":"x","criterion":"y","confirm":True}).status_code == 403
    assert c.get(base, headers={"Authorization": "Bearer invalid"}).status_code == 401
    with sqlite3.connect(db) as raw:
        raw.execute("INSERT INTO agent_memories(agent_id,user_id,kind,content,updated_at) VALUES(?,?,?,?,0)",
                    (aid, member_id, "fact", "private note marker"))
    c.put(base + "/settings", json={"attempts_per_day":2,"confirm":True}).raise_for_status()
    set_mode(c, base, "active")
    time.sleep(.12)
    assert not payloads and current(c, base)["usage"]["attempts"] == 0
    gid = goal(c, base)
    assert c.put(different + "/goals/" + gid + "/status",
                 json={"status":"paused","confirm":True}).status_code == 404
    assert c.post(different + "/goals", json={"objective":"Other","criterion":"Evidence",
                   "depends_on":gid,"confirm":True}).status_code == 404
    first = until(c, base, lambda value: value["goals"][0]["used_steps"] == 1)
    assert first["goals"][0]["next_run"] is None
    assert first["usage"]["attempts"] == 2
    assert first["usage"]["reported_attempts"] == 1
    assert first["usage"]["input_tokens"] == 130 and first["usage"]["output_tokens"] == 14
    assert not payloads[0].get("tools")
    assert "private note marker" not in str(payloads)
    assert any(event["provider"] == "working" for event in first["timeline"])
    signal = base + "/goals/" + gid + "/signal"
    payload = {"evidence":"The launch checklist has changed.", "confirm":True}
    assert c.post(signal, json=payload).json()["accepted"]
    assert not c.post(signal, json=payload).json()["accepted"]
    bounded = until(c, base, lambda value: "Daily cognitive" in value["goals"][0]["progress"])
    assert bounded["usage"]["attempts"] == 2 and len(payloads) == 1


def test_restart_executes_checkpoint_without_repeating_decision(tmp_path):
    from app.database.store import MIGRATIONS

    db = tmp_path / "controller.sqlite3"
    token = SecretStr("local test owner " + "x" * 32)
    policy = Settings(token, db, (ProviderConfig("fake", "https://fixture.test", "free", SecretStr("fixture")),))
    transport = httpx.MockTransport(lambda _: pytest.fail("Restart should execute only the stored decision"))

    def controller():
        return TestClient(create_app(policy, transport), headers={"Authorization": "Bearer " + token.get_secret_value()})

    # Start from managed-agent schema 27 and preserve seeded registry data through the upgrade.
    with sqlite3.connect(db) as raw:
        for migration in sorted(MIGRATIONS.glob("*.sql"))[:27]:
            raw.executescript(migration.read_text())
        raw.execute("PRAGMA user_version=27")
        raw.execute("""INSERT INTO agents(id,name,description,avatar,purpose,identity_md,soul_md,knowledge_md,
            routes,grants,concurrency,max_tokens,daily_tokens,turns,calls)
            VALUES('seeded','Atlas Scout','','✦','','','','','[]','[]',1,512,2000,2,2)""")
    with controller() as c:
        assert current(c, path("seeded"))["mode"] == "off"
        aid = create(c, grants=["calendar.calculate"])
        base = path(aid)
        gid = goal(c, base)
    # Recreate the crash boundary after decision commit and before execution.
    with sqlite3.connect(db) as raw:
        raw.execute("UPDATE cognitive_policies SET mode='active' WHERE agent_id=?", (aid,))
        raw.execute("UPDATE cognitive_goals SET pending=?,lease='interrupted' WHERE id=?",
                    (json.dumps({"action":"calculate_date","summary":"Calculate the next release day.",
                                 "start":"2026-12-04","days":3}), gid))
    with controller() as c:
        state = until(c, base, lambda value: value["goals"][0]["used_steps"] == 1)
        assert state["usage"]["attempts"] == 0
        assert [e["kind"] for e in state["evidence"]] == ["observed"]
        assert "2026-12-07" in state["evidence"][0]["content"]
        assert len([e for e in state["timeline"] if e["phase"] == "execute"]) == 1
        set_mode(c, base, "paused")
    with controller() as c:
        state = current(c, base)
        assert state["mode"] == "paused" and state["goals"][0]["used_steps"] == 1


def test_stateful_subgoal_dependency_and_memory_recall(team):
    c, db = team
    requests = []

    def plan(request):
        payload = json.loads(json.loads(request.content)["messages"][-1]["content"])
        requests.append(payload)
        if payload["parent_scope"]:
            if not payload["evidence"]:
                return result("calculate_date", "Compute the release date.", start="2026-12-04", days=3)
            assert payload["evidence"][0]["kind"] == "observed"
            return result("finish", "The release date calculation returned 2026-12-07.")
        if payload["objective"] == "Check release tooling":
            assert any("2026-12-07" in entry["content"] for entry in payload["past_notes"])
            return result("wait", "Need a new tooling observation.")
        if not payload["evidence"]:
            return result("delegate", "Separate release date calculation.", subgoal="Calculate the release date",
                          criterion="Calculate the release date three days after December 4.")
        return result("finish", "The subgoal verified the release date is 2026-12-07.")

    c.app.state.router.providers = [asyncio.run(provider("first", plan))]
    aid = create(c, grants=["calendar.calculate"])
    base = path(aid)
    c.put(base + "/profile", json={"interests": "release dates", "learned_guidance": "Check calendar arithmetic.",
                                   "confirm": True}).raise_for_status()
    first = goal(c, base)
    dependent = goal(c, base, "Check release tooling", depends_on=first)
    assert c.put(base + "/goals/" + first, json={"objective":"A","criterion":"B",
                 "depends_on":dependent,"confirm":True}).status_code == 422
    set_mode(c, base, "active")
    state = until(c, base, lambda value: any(e["kind"] == "observed" for e in value["evidence"]))
    child = next(g["id"] for g in state["goals"] if g["parent_id"])
    with sqlite3.connect(db) as raw:
        raw.execute("UPDATE cognitive_goals SET next_run=0 WHERE id=?", (child,))
    c.portal.call(c.app.state.cognition.ready.set)
    state = until(c, base, lambda value: (len(value["goals"]) == 3
                    and sum(g["status"] == "complete" for g in value["goals"]) == 2
                    and any(g["id"] == dependent and g["used_steps"] == 1 for g in value["goals"])), timeout=13)
    assert len(requests) == 5
    assert requests[0]["learned_profile"]["interests"] == "release dates"
    assert len([entry for entry in state["evidence"] if entry["kind"] == "observed"]) == 2
    assert any(entry["content"].startswith("Subgoal result:") for entry in state["evidence"])
    with sqlite3.connect(db) as sqlite:
        assert sqlite.execute("PRAGMA foreign_key_check").fetchall() == []


def test_emergency_stop_and_denied_background_tools(team):
    c, _ = team
    requests = []

    async def slow(request):
        requests.append(json.loads(json.loads(request.content)["messages"][-1]["content"]))
        if len(requests) == 1:
            return result("observe_time", "Get the current date.")
        await asyncio.sleep(60)
        return result("finish", "Unreachable reply.")

    c.app.state.router.providers = [asyncio.run(provider("first", slow))]
    aid = create(c, grants=["clock.read"], calls=0)
    base = path(aid)
    gid = goal(c, base)
    set_mode(c, base, "active")
    failed = until(c, base, lambda value: value["goals"][0]["failures"] == 1)
    assert not failed["evidence"] and "observe_time" not in requests[0]["actions"]
    c.app.state.router.cooldowns.clear()
    c.post(base + "/goals/" + gid + "/signal",
           json={"evidence":"Owner confirmed the need for a new check.","confirm":True}).raise_for_status()
    until(c, base, lambda value: value["usage"]["attempts"] == 2)
    set_mode(c, base, "stop")
    stopped = current(c, base)
    assert stopped["mode"] == "off"
    assert stopped["goals"][0]["status"] == "paused" and not stopped["goals"][0]["running"]
    assert all(entry["kind"] == "owner" for entry in stopped["evidence"])


def test_managed_job_status_wakes_agent_without_passing_job_output(team):
    c, db = team
    inputs = []

    def answer(request):
        content = json.loads(request.content)["messages"][-1]["content"]
        if not content.startswith('{"objective":'):
            return httpx.Response(200, json={"choices": [{"message": {"content": "Private scheduled job result"}}]})
        inputs.append(json.loads(content))
        return result("wait", "Waiting for a meaningful job status change.")

    c.app.state.router.providers = [asyncio.run(provider("first", answer))]
    aid = create(c)
    base = path(aid)
    goal(c, base)
    c.put(base + "/settings", json={"observe_jobs":True,"confirm":True}).raise_for_status()
    set_mode(c, base, "active")
    until(c, base, lambda state: state["goals"][0]["used_steps"] == 1)
    scheduled = f"/v1/agents/manage/{aid}/schedule"
    c.put(scheduled, json={"enabled":True,"interval_seconds":60,"prompt":"Prepare the report.",
                           "confirm":True}).raise_for_status()

    def due(when):
        with sqlite3.connect(db) as raw:
            raw.execute("UPDATE job_schedules SET next_run=? WHERE agent_id=?", (when, aid))

    due(1)
    seen = until(c, base, lambda state: state["goals"][0]["used_steps"] == 2)
    assert len([e for e in seen["evidence"] if e["kind"] == "job"]) == 1
    assert inputs[-1]["evidence"][0]["kind"] == "job"
    assert "Private scheduled job result" not in str(inputs)
    due(2)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        jobs = c.get("/v1/jobs").raise_for_status().json()
        if sum(job["status"] == "succeeded" for job in jobs) == 2:
            break
        time.sleep(.04)
    assert sum(job["status"] == "succeeded" for job in jobs) == 2
    assert current(c, base)["usage"]["attempts"] == 2
