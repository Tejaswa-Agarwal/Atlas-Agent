import asyncio
import json
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import ProviderConfig, Settings
from app.tools.registry import TOOLS


def call(call_id, name="utc_now", arguments="{}"):
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}


def response(content=None, calls=None):
    return httpx.Response(200, json={"choices": [{"message": {"content": content, "tool_calls": calls or []}}]})


@pytest.fixture
def run(tmp_path):
    from app.main import create_app
    def request(handler, grants=frozenset({"clock.read", "calendar.calculate"})):
        token = SecretStr("test")
        providers = tuple(ProviderConfig(n, f"https://{n}.test", n, token) for n in ("nvidia", "openrouter"))
        settings = Settings(token, tmp_path / "db", providers, grants)
        with TestClient(create_app(settings, httpx.MockTransport(handler))) as client:
            return client.post("/v1/chat", headers={"Authorization": "Bearer test"},
                               json={"messages": [{"role": "user", "content": "Use the clock"}], "use_tools": True})
    return request


def test_multistep_fallback_and_replay(run):
    first = None
    def upstream(request):
        nonlocal first
        history = json.loads(request.content)["messages"]
        if len(history) == 1:
            return response(calls=[call("one")])
        if len(history) == 3:
            assert history[-1]["tool_call_id"] == "one"
            if request.url.host == "nvidia.test":
                first = history
                return httpx.Response(429)
            assert history == first
            return response(calls=[call("two")])
        result = json.loads(history[-1]["content"])
        assert result == {"outcome": "reused", "result": json.loads(first[-1]["content"])["result"]}
        return response("done")
    result = run(upstream)
    assert result.status_code == 200
    assert result.json()["provider"] == "openrouter"


def test_dispatch_checks_and_schema(run):
    def upstream(request):
        body = json.loads(request.content)
        assert [tool["function"]["name"] for tool in body["tools"]] == ["offset_date"]
        history = body["messages"]
        if len(history) == 1:
            return response(calls=[call("1"), call("2", "offset_date"),
                                   call("3", "offset_date", '{"start":"2024-02-28","days":1}')])
        assert [json.loads(m["content"])["outcome"] for m in history[-3:]] == ["denied", "invalid", "success"]
        assert json.loads(history[-1]["content"])["result"] == "2024-02-29"
        return response("done")
    assert run(upstream, frozenset({"calendar.calculate"})).status_code == 200


@pytest.mark.parametrize("batch,turns", [(1, 8), (6, 2), (11, 1)])
def test_budgets(run, batch, turns):
    count = 0
    def upstream(request):
        nonlocal count
        count += 1
        return response(calls=[call(str(i)) for i in range(batch)])
    result = run(upstream)
    assert result.status_code == 422
    assert "execution limit" in result.json()["detail"]
    assert count == turns


def test_timeouts(run, monkeypatch):
    async def slow(args):
        await asyncio.sleep(2)
        return "late"

    monkeypatch.setitem(TOOLS, "utc_now", replace(TOOLS["utc_now"], timeout=0.01, handler=slow))
    def upstream(request):
        history = json.loads(request.content)["messages"]
        if len(history) == 1:
            return response(calls=[call("1")])
        assert json.loads(history[-1]["content"])["outcome"] == "timeout"
        return response("timed out")

    assert run(upstream).status_code == 200
    from app.core import controller_limits
    load = controller_limits.load

    async def short_timeout(state):
        policy = await load(state)
        return policy.model_copy(update={"interactive_timeout": 0.001})

    monkeypatch.setattr(controller_limits, "load", short_timeout)
    assert run(upstream).status_code == 504
