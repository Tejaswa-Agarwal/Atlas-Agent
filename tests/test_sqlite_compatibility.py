from dataclasses import replace
import shutil
import sqlite3
import time

from fastapi.testclient import TestClient

from app.database import store
from app.main import create_app


def test_legacy_run_default_upgrade(team, tmp_path, monkeypatch):
    client, _ = team
    config = client.app.state.settings
    old_path = tmp_path / "legacy.sqlite3"
    old_config = replace(config, database=old_path)
    old_migrations = tmp_path / "migrations"
    old_migrations.mkdir()
    for path in sorted(store.MIGRATIONS.glob("*.sql"))[:15]:
        shutil.copyfile(path, old_migrations / path.name)
    run_schema = old_migrations / "009_chat_runs.sql"
    run_schema.write_text(run_schema.read_text().replace("CAST(strftime('%s','now') AS INTEGER)", "unixepoch()"))

    async def legacy_discord_configuration(_):
        return False, None, False, "none", "slash"

    with monkeypatch.context() as scope:
        scope.setattr(store, "MIGRATIONS", old_migrations)
        scope.setattr("app.main.discord_configuration", legacy_discord_configuration)
        with TestClient(create_app(old_config), headers=client.headers):
            pass
        conversation = "legacy-conversation"
        with sqlite3.connect(old_path) as db:
            owner = db.execute("SELECT id FROM users WHERE role='owner'").fetchone()[0]
            db.execute("INSERT INTO conversations(id,creator,name) VALUES(?,?,'Existing')", (conversation, owner))
            db.execute("""INSERT INTO chat_runs(id,author,conversation_id,prompt,status,created_at)
                        VALUES('existing',?,?,'Previous prompt','completed',123)""", (owner, conversation))
            db.execute("INSERT INTO discord_integration(id,enabled) VALUES(1,0)")
            db.execute("INSERT INTO chat_events VALUES(42,'existing','text','History')")

    with TestClient(create_app(old_config), headers=client.headers) as upgraded:
        discord = upgraded.get("/v1/integrations/discord").raise_for_status().json()
        assert discord["overridden"] and discord["message_mode"] == "slash"
        response = upgraded.post("/v1/runs", json={"prompt":"New prompt", "conversation_id":conversation})
        response.raise_for_status()
        run_id = response.json()["id"]
        with sqlite3.connect(old_path) as db:
            assert db.execute("SELECT prompt,created_at FROM chat_runs WHERE id='existing'").fetchone() == ("Previous prompt", 123)
            assert db.execute("SELECT value FROM chat_events WHERE id=42").fetchone() == ("History",)
            current = db.execute("SELECT created_at FROM chat_runs WHERE id=?", (run_id,)).fetchone()[0]
            assert abs(current - time.time()) < 30
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert db.execute("PRAGMA user_version").fetchone() == (27,)
