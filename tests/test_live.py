"""Opt-in free-model live chat checks. Each test enables exactly one provider."""
import json
import os
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def assert_completed_stream(client, run):
    with client.stream("GET", f"/v1/runs/{run}/stream") as stream:
        stream.raise_for_status()
        event = ""
        saw_text = False
        terminal = None
        for line in stream.iter_lines():
            if line.startswith("event: "):
                event = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
                if event == "update" and data["kind"] == "text":
                    saw_text = True
                elif event == "terminal":
                    terminal = data
    assert terminal == "completed"
    assert saw_text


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
    config = Settings.load()
    providers = tuple(p for p in config.providers if p.name == name)
    assert providers, f"Configure the free {name} route"
    config = replace(config, database=tmp_path / "stream.sqlite3", providers=providers, discord_token=None)
    with TestClient(create_app(config), headers={"Authorization": "Bearer " + config.token.get_secret_value()}) as client:
        response = client.post("/v1/runs", json={"prompt": "Reply with Ready."})
        run = response.raise_for_status().json()["id"]
        assert_completed_stream(client, run)
        assert client.get("/v1/session").json()[-1]["reply"]


@pytest.mark.skipif(os.getenv("ATLAS_LIVE_TESTS") != "1", reason="requires explicit live inference opt-in")
def test_live_streamed_image(tmp_path):
    import secrets
    import struct
    import zlib

    from app.api.provider_setup import eligible
    from app.config import DEFAULTS

    model = os.getenv("ATLAS_LIVE_IMAGE_MODEL")
    if not model:
        pytest.skip("Set ATLAS_LIVE_IMAGE_MODEL to an approved free vision model")
    assert model != "openrouter/free" and eligible("openrouter", model), "Use a specific OpenRouter :free model"
    config = Settings.load()
    providers = tuple(p for p in config.providers if p.name == "openrouter")
    assert providers, "Configure the free OpenRouter route"
    config = replace(config, database=tmp_path / "image.sqlite3", providers=providers, discord_token=None)

    # Neutral attachment name and prompt leave the PNG as the only source of its color.
    color, rgb = secrets.choice((("red", b"\xff\x00\x00"), ("blue", b"\x00\x00\xff")))
    def png_chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    size = 128
    png = (b"\x89PNG\r\n\x1a\n"
           + png_chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
           + png_chunk(b"IDAT", zlib.compress((b"\x00" + rgb * size) * size))
           + png_chunk(b"IEND", b""))

    headers = {"Authorization": "Bearer " + config.token.get_secret_value()}
    with TestClient(create_app(config), headers=headers) as client:
        client.put("/v1/provider-setup/openrouter", json={
            "base_url": DEFAULTS["openrouter"][0], "model": model, "enabled": True, "confirm": True,
        }).raise_for_status()
        thread = client.post("/v1/conversations", json={"name": "Vision check"}).raise_for_status().json()["id"]
        upload = client.post(f"/v1/conversations/{thread}/files", params={"name": "fixture.png"}, content=png)
        run = client.post("/v1/runs", json={
            "conversation_id": thread, "file_id": upload.raise_for_status().json()["id"],
            "prompt": "What is the dominant color in the attached image? Reply with just the color.",
        }).raise_for_status().json()["id"]
        assert_completed_stream(client, run)
        turns = client.get("/v1/session", params={"conversation_id": thread}).raise_for_status().json()
        assert turns[-1]["reply"].lower().strip(" .\n") == color
