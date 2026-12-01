from contextlib import asynccontextmanager
from pathlib import Path
import os
import sqlite3

import aiosqlite

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


@asynccontextmanager
async def open_database(path: Path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Session text is private. Apply owner-only access on new files and v1 upgrades.
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)
    for suffix in ("-wal", "-shm"):
        try:
            Path(str(path) + suffix).chmod(0o600)
        except FileNotFoundError:
            pass
    async with aiosqlite.connect(path, isolation_level=None) as db:
        await db.execute("PRAGMA foreign_keys=ON")
        await db.execute("PRAGMA busy_timeout=5000")
        async with db.execute("PRAGMA journal_mode=WAL") as cursor:
            if (await cursor.fetchone())[0] != "wal":
                raise RuntimeError("SQLite WAL mode required")
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute("PRAGMA user_version") as cursor:
            version, = await cursor.fetchone()
        files = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
        if version > len(files):
            raise RuntimeError("Unsupported database schema version")
        for number, file in enumerate(files[version:], version + 1):
            # Execute individually to preserve the write transaction across all upgrades.
            statement = ""
            for line in file.read_text().splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    await db.execute(statement)
                    statement = ""
            if statement.strip():
                raise RuntimeError(f"Incomplete SQL in {file.name}")
            await db.execute(f"PRAGMA user_version={number}")
        if version == 0:
            await db.execute("UPDATE installation SET state='unclaimed' WHERE id=1")
        await db.commit()
        yield db
