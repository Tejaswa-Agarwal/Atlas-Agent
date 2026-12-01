"""Opt-in free-model live chat checks. Each test enables exactly one provider."""
import os
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_TESTS") != "1", reason="requires explicit live inference opt-in")
@pytest.mark.parametrize("name", ["nvidia", "openrouter"])
def test_live_provider(name, tmp_path):
    config = Settings.load()
    selected = tuple(p for p in config.providers if p.name == name)
    assert selected, f"Configure {name} credentials and include it in ATLAS_PROVIDER_PRIORITY"
    config = replace(config, database=tmp_path / "live.sqlite3", providers=selected)
    with TestClient(create_app(config)) as client:
        result = client.post("/v1/chat", headers={"Authorization": "Bearer " + config.token.get_secret_value()},
                             json={"messages": [{"role": "user", "content": "Reply with the word ready."}]})
    assert result.status_code == 200, result.text
    assert result.json()["provider"] == name
    assert result.json()["reply"].strip()


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_TESTS") != "1", reason="requires explicit live inference opt-in")
def test_live_multistep(tmp_path, caplog):
    config = replace(Settings.load(), database=tmp_path / "agent.sqlite3")
    with TestClient(create_app(config)) as client, caplog.at_level("INFO", logger="uvicorn.error.atlas.execution"):
        result = client.post("/v1/chat", headers={"Authorization": "Bearer " + config.token.get_secret_value()},
                             json={"use_tools": True, "messages": [{"role": "user", "content":
                                   "Call utc_now. Then pass its date and days=7 to offset_date. Return the resulting date."}]})
    assert result.status_code == 200, result.text
    assert "tool=utc_now outcome=success" in caplog.text
    assert "tool=offset_date outcome=success" in caplog.text


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_TESTS") != "1", reason="requires explicit live inference opt-in")
def test_live_memory_recall(tmp_path):
    from secrets import token_hex

    code = token_hex(4)
    config = replace(Settings.load(), database=tmp_path / "recall.sqlite3", discord_token=None)
    with TestClient(create_app(config), headers={"Authorization": "Bearer " + config.token.get_secret_value()}) as client:
        client.post("/v1/memories", json={"content": f"The fictional juniper archive label is {code}."}).raise_for_status()
        result = client.post("/v1/session", json={"prompt": "What is the juniper archive label? Copy the label exactly."})
        result.raise_for_status()
        assert code in result.json()["reply"].lower()


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_TESTS") != "1", reason="requires explicit live inference opt-in")
def test_live_file_proposal(tmp_path):
    config = replace(Settings.load(), database=tmp_path / "write.sqlite3", discord_token=None,
                     tool_permissions=frozenset({"files.propose"}))
    with TestClient(create_app(config), headers={"Authorization": "Bearer " + config.token.get_secret_value()}) as client:
        result = client.post("/v1/chat", json={"use_tools":True, "messages":[{"role":"user",
            "content":"Call file_write exactly once to propose agenda.txt with the single word Monday as its content."}]})
        result.raise_for_status()
        ids = result.json()["write_proposals"]
        assert len(ids)==1
        proposal = client.get(f"/v1/write-proposals/{ids[0]}").json()
        assert proposal["name"]=="agenda.txt" and proposal["content"].strip()=="Monday"
        assert proposal["status"]=="pending"
        client.post(f"/v1/write-proposals/{ids[0]}/decision",json={"confirm":True,"approve":True}).raise_for_status()
        assert next(tmp_path.rglob("agenda.txt")).read_text()==proposal["content"]


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_TESTS") != "1", reason="requires explicit live inference opt-in")
def test_live_background_job(tmp_path):
    import time

    config = replace(Settings.load(), database=tmp_path / "jobs.sqlite3", discord_token=None)
    with TestClient(create_app(config), headers={"Authorization": "Bearer " + config.token.get_secret_value()}) as c:
        job = c.post("/v1/jobs",json={"prompt":"Reply with the word ready."})
        job.raise_for_status()
        url = "/v1/jobs/" + job.json()["id"]
        deadline = time.monotonic() + config.job_timeout + 10
        while time.monotonic()<deadline:
            record = c.get(url).json()
            if record["status"] in {"succeeded","failed"}:
                break
            time.sleep(.3)
        assert record["status"]=="succeeded" and record["result"]["reply"].strip()


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_TESTS") != "1", reason="requires explicit live inference opt-in")
@pytest.mark.parametrize("name", ["nvidia","openrouter"])
def test_live_streamed_conversation(name, tmp_path):
    import time
    config = Settings.load()
    providers = tuple(p for p in config.providers if p.name==name)
    assert providers, f"Configure the free {name} route"
    config = replace(config,database=tmp_path/"stream.sqlite3",providers=providers)
    with TestClient(create_app(config),headers={"Authorization":"Bearer "+config.token.get_secret_value()}) as client:
        response = client.post("/v1/runs",json={"prompt":"Reply with Ready."})
        response.raise_for_status()
        url = "/v1/runs/"+response.json()["id"]
        deadline = time.monotonic()+180
        while time.monotonic()<deadline:
            result = client.get(url).json()
            if result["status"]!="running":
                break
            time.sleep(.25)
        assert result["status"]=="completed"
        assert any(e["kind"]=="text" for e in result["events"])
        assert client.get("/v1/session").json()[-1]["reply"]
