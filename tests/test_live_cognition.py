"""Opt-in background qualification using a configured free provider and real search."""
from dataclasses import replace
import os
from secrets import token_urlsafe
import time

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest

from app.config import Settings
from app.main import create_app
from test_cognition import current, path, set_mode
from test_managed_agents import create


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_COGNITION") != "1", reason="requires authorized live cognition and real SearXNG")
def test_live_independent_research_cycle(tmp_path):
    config = Settings.load()
    selected = tuple(p for p in config.providers if p.name in {"nvidia", "openrouter"})
    if not selected or not config.search_url:
        pytest.skip("Configure a free NVIDIA or OpenRouter route and an actual SearXNG URL")
    owner = SecretStr(token_urlsafe(32))
    config = replace(config, providers=selected, token=owner, database=tmp_path / "live.sqlite3")
    with TestClient(create_app(config), headers={"Authorization": "Bearer " + owner.get_secret_value()}) as client:
        client.post("/v1/integrations/searxng/test", json={"confirm": True}).raise_for_status()
        aid = create(client, name="Research qualification", experimental=True,
                     purpose="Study public history and retain sourced findings for future exploration.",
                     soul_md="Use public search evidence, save a research note, and reflect on a new finding before concluding a research goal.")
        base = path(aid)
        tier = {"thinking": "off", "output_tokens": 1200, "attempt_seconds": 35, "deadline_seconds": 60}
        client.put(base + "/settings", json={
            "confirm": True, "self_goals": True, "independent_notes": True, "autonomous_research": True,
            "learn_from_evidence": True, "idle_seconds": 15, "attempts_per_day": 18, "research_per_day": 2,
            "research_topics": ["History of sundials", "Ancient irrigation history"],
            "lightweight": tier, "primary": tier, "advanced": tier,
        }).raise_for_status()
        set_mode(client, base, "active")
        expiry = time.monotonic() + 240
        try:
            while time.monotonic() < expiry:
                state = current(client, base)
                for discovery in state["discoveries"]:
                    gid = discovery["goal_id"]
                    filename = f"agent-research-{gid}.md"
                    if (discovery["sources"] and discovery["insight"] and len(state["goals"]) >= 2
                            and any(file["name"] == filename for file in state["files"])):
                        document = client.get(base + "/workspace/" + filename).raise_for_status().json()["content"]
                        assert discovery["sources"][0]["url"] in document
                        assert len({g["topic"] for g in state["goals"]}) >= 2
                        print("Live qualification completed with", state["usage"]["attempts"], "inference attempts.")
                        return
                if state["exploration"] and state["exploration"]["recovery"] == "configuration" and not state["goals"]:
                    break
                time.sleep(2)
            pytest.fail(str({
                "goals": [g["status"] for g in state["goals"]],
                "discoveries": len(state["discoveries"]), "notes": len(state["files"]),
                "lessons": len(state["lessons"]), "reliability": state["reliability"],
                "errors": [e["summary"] for e in state["timeline"] if e["phase"] in {"error", "diagnostic", "idle"}][:6],
            }))
        finally:
            set_mode(client, base, "stop")
