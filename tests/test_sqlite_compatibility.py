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

    async def legacy_database():
        async with store.open_database(old_path):
            pass

    with monkeypatch.context() as scope:
        scope.setattr(store, "MIGRATIONS", old_migrations)
        import asyncio
        asyncio.run(legacy_database())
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
            assert db.execute("PRAGMA user_version").fetchone() == (57,)


def test_schema_56_library_upgrade_preserves_chunks_and_timestamp(tmp_path, monkeypatch):
    import asyncio

    path = tmp_path / "library.sqlite3"
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    for migration in sorted(store.MIGRATIONS.glob("*.sql"))[:56]:
        shutil.copyfile(migration, legacy / migration.name)

    async def migrate(target=path):
        async with store.open_database(target):
            pass

    with monkeypatch.context() as scope:
        scope.setattr(store, "MIGRATIONS", legacy)
        asyncio.run(migrate())
        with sqlite3.connect(path) as db:
            assert db.execute("PRAGMA user_version").fetchone() == (56,)
            db.execute("""INSERT INTO library_files(id,author,name,size,created_at)
                          SELECT 'saved',id,'archive.txt',6,123 FROM users WHERE role='owner'""")
            db.executemany("INSERT INTO library_parts VALUES('saved',?,?)", [(0, b"abc"), (1, b"def")])

    backup = tmp_path / "before.sqlite3"
    with sqlite3.connect(path) as original, sqlite3.connect(backup) as snapshot:
        original.backup(snapshot)
    asyncio.run(migrate())
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT folder_id,created_at,modified_at,size FROM library_files").fetchall() == [
            (None, 123, 123, 6)
        ]
        assert db.execute("SELECT content FROM library_parts ORDER BY part").fetchall() == [(b"abc",), (b"def",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []

    restored = tmp_path / "restored.sqlite3"
    with sqlite3.connect(backup) as snapshot, sqlite3.connect(restored) as recovered:
        snapshot.backup(recovered)
    with monkeypatch.context() as scope:
        scope.setattr(store, "MIGRATIONS", legacy)
        asyncio.run(migrate(restored))
        with sqlite3.connect(restored) as recovered:
            assert recovered.execute("PRAGMA user_version").fetchone()==(56,)
            assert recovered.execute("PRAGMA integrity_check").fetchone()==("ok",)
            assert recovered.execute("SELECT name,size,created_at FROM library_files").fetchone()==("archive.txt",6,123)
            assert recovered.execute("SELECT content FROM library_parts ORDER BY part").fetchall()==[(b"abc",),(b"def",)]
    asyncio.run(migrate(restored))
    with sqlite3.connect(restored) as db:
        assert db.execute("PRAGMA user_version").fetchone()==(57,)
        assert db.execute("PRAGMA foreign_key_check").fetchall()==[]
