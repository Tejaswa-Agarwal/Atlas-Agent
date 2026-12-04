import asyncio
from dataclasses import replace
import json
import sqlite3
from threading import Event

import httpx
import pytest

from app.config import DEFAULTS, GEMINI_ROUTE
from app.providers.gemini import GeminiProvider
from test_chat_runs import chunk, provider, wait
from test_cognition import goal, path, result, set_mode, until
from test_managed_agents import create


def configure(client, base, **fields):
    return client.put(base + "/settings", json={"confirm": True, **fields}).raise_for_status()


def test_tier_budgets_use_nvidia_contract_without_changing_shared_route(team):
    client, db = team
    requests = []

    def reply(request):
        requests.append(json.loads(request.content))
        return result("wait", "Wait for owner evidence.")

    nvidia = asyncio.run(provider("nvidia", reply))
    nvidia.config = replace(nvidia.config, base_url=DEFAULTS["nvidia"][0], model=DEFAULTS["nvidia"][1],
                            max_tokens=50000, timeout_seconds=80)
    nvidia.model = nvidia.config.model
    client.app.state.router.providers = [nvidia]
    base = path(create(client, max_tokens=1024, daily_tokens=100000))
    initial = goal(client, base, "Initial review")
    primary = goal(client, base, "Primary review")
    advanced = goal(client, base, "Advanced review")
    with sqlite3.connect(db) as sql:
        sql.execute("UPDATE cognitive_goals SET used_steps=3 WHERE id=?", (advanced,))
        sql.executemany("""INSERT INTO cognitive_evidence(goal_id,kind,content,created_at)
            VALUES(?,'owner',?,0)""", ((primary, "Release evidence"), (primary, "Readiness verified")))
    configure(client, base,
              lightweight={"output_tokens": 360, "thinking": "off"},
              primary={"output_tokens": 4096, "thinking": "on", "reasoning_budget": 1000, "attempt_seconds": 70,
                       "deadline_seconds": 180},
              advanced={"output_tokens": 32768, "thinking": "on", "reasoning_budget": 32768})
    assert client.get(base).json()["settings"]["primary"]["deadline_seconds"] == 180
    set_mode(client, base, "active")
    state = until(client, base, lambda snapshot: all(g["progress"] for g in snapshot["goals"]), timeout=16)
    assert next(g for g in state["goals"] if g["id"] == initial)["used_steps"] == 1
    sent = {json.loads(body["messages"][-1]["content"])["objective"]: body for body in requests}
    assert sent["Initial review"]["max_tokens"] == 360
    assert sent["Initial review"]["chat_template_kwargs"] == {"enable_thinking": False}
    assert "reasoning_budget" not in sent["Initial review"]
    assert sent["Primary review"]["reasoning_budget"] == 1000
    assert sent["Primary review"]["max_tokens"] == 4096
    assert sent["Advanced review"]["chat_template_kwargs"] == {"enable_thinking": True}
    assert sent["Advanced review"]["max_tokens"] == 32768
    assert sent["Advanced review"]["reasoning_budget"] == 32512
    assert state["usage"]["reserved_tokens"] == 360 + 4096 + 32768
    assert nvidia.config.max_tokens == 50000 and nvidia.config.thinking == "provider"


@pytest.mark.parametrize(("body", "status", "reason"), [
    ({"choices": [{"finish_reason":"length","message":{"content":'{"action":"wait","summary":"Wait."}'}}]}, 200,
     "Output truncated at the generation limit."),
    ({"choices": [{"finish_reason":"stop","message":{"content":None,"reasoning_content":"internal marker","tool_calls":None}}]}, 200,
     "The provider returned no final answer."),
    ({"choices": [{"message":{"content":"invalid internal marker"}}]}, 200, "The final answer was not valid JSON."),
    ({"choices": [{"message":{"content":'{"action":"invalid internal marker"}'}}]}, 200,
     "The final JSON did not match an allowed decision."),
    ({"error":{"message":"provider internal marker"}}, 503, "The provider reported a server error."),
])
def test_failure_class_is_sanitized_and_fallback_runs(team, body, status, reason):
    client, _ = team
    seen = []

    def second(request):
        seen.append(json.loads(request.content))
        return result("wait", "Fallback returned a valid decision.")

    client.app.state.router.providers = [
        asyncio.run(provider("first", lambda _: httpx.Response(status, json=body))),
        asyncio.run(provider("second", second)),
    ]
    client.app.state.router.retries = 0
    base = path(create(client, max_tokens=200))
    configure(client, base, lightweight={"output_tokens": 2048, "thinking": "off"})
    goal(client, base)
    set_mode(client, base, "active")
    state = until(client, base, lambda snapshot: snapshot["goals"][0]["used_steps"] == 1)
    assert any(entry["summary"] == reason and entry["provider"] == "first" for entry in state["timeline"])
    assert "internal marker" not in json.dumps(state)
    assert state["usage"]["attempts"] == 2
    assert seen[0]["max_tokens"] == 1024
    assert "chat_template_kwargs" not in seen[0] and "reasoning_budget" not in seen[0]


@pytest.mark.parametrize("overall", [1, 4])
def test_attempt_timeout_and_overall_deadline(team, overall):
    client, _ = team
    fallback = []

    async def slow(request):
        await asyncio.sleep(10)

    def backup(request):
        fallback.append(True)
        return result("wait", "Fallback ran.")

    client.app.state.router.providers = [
        asyncio.run(provider("first", slow)),
        asyncio.run(provider("second", backup)),
    ]
    client.app.state.router.retries = 0
    base = path(create(client))
    configure(client, base, lightweight={"attempt_seconds": 2 if overall == 1 else 1,
                                         "deadline_seconds": overall})
    goal(client, base)
    set_mode(client, base, "active")
    if overall == 1:
        state = until(client, base, lambda snapshot: snapshot["goals"][0]["failures"])
        assert "The overall cognitive inference deadline expired." in [e["summary"] for e in state["timeline"]]
        assert not fallback
    else:
        state = until(client, base, lambda snapshot: snapshot["goals"][0]["used_steps"] == 1)
        assert "The provider attempt timed out." in [e["summary"] for e in state["timeline"]]
        assert fallback


def test_native_gemini_thinking_budget_and_truncation(team):
    client, _ = team

    def upstream(request):
        config = json.loads(request.content)["generationConfig"]
        assert config["thinkingConfig"] == {"thinkingBudget": 900}
        assert config["maxOutputTokens"] == 2048
        frame = {"candidates":[{"finishReason":"MAX_TOKENS","content":{"parts":[{"thought": True, "text":"discarded"}]}}]}
        return httpx.Response(200, text="data: " + json.dumps(frame) + "\n\n")

    route = asyncio.run(provider("gemini", upstream))
    settings = replace(route.config, base_url=GEMINI_ROUTE[0], model=GEMINI_ROUTE[1], max_tokens=4000)
    client.app.state.router.providers = [GeminiProvider(settings, route.client)]
    base = path(create(client))
    configure(client, base, lightweight={"output_tokens":2048, "thinking":"on", "reasoning_budget":900})
    goal(client, base)
    set_mode(client, base, "active")
    state = until(client, base, lambda snapshot: snapshot["goals"][0]["failures"])
    assert state["goals"][0]["progress"] == "Output truncated at the generation limit."
    assert "discarded" not in json.dumps(state)

def test_interactive_run_preempts_a_long_cognitive_attempt(team):
    client, _ = team
    started = Event()
    interrupted = Event()

    async def respond(request):
        if json.loads(request.content)["stream"]:
            return httpx.Response(200, content=chunk("Interactive reply", "stop"))
        if not started.is_set():
            started.set()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                interrupted.set()
                raise
        return result("wait", "Wait for more evidence.")

    client.app.state.router.providers = [asyncio.run(provider("first", respond))]
    base = path(create(client))
    configure(client, base, lightweight={"attempt_seconds":120,"deadline_seconds":240})
    goal(client, base)
    set_mode(client, base, "active")
    assert started.wait(timeout=6)
    run = client.post("/v1/runs", json={"prompt":"Start interactive work"}).raise_for_status().json()["id"]
    wait(client, "/v1/runs/" + run, lambda item: item["status"] == "completed")
    assert interrupted.is_set()
    state = until(client, base, lambda snapshot: snapshot["goals"][0]["used_steps"] == 1)
    assert not [event for event in state["timeline"] if event["phase"] == "error"]
