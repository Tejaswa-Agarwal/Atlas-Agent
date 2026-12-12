from contextlib import asynccontextmanager
from pathlib import Path
import os
import sqlite3

import aiosqlite

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


async def check_sqlite():
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise RuntimeError(f"Atlas requires SQLite 3.35+ in its Python runtime; found {sqlite3.sqlite_version}. "
                           "Install Python linked against a compatible SQLite library.")
    try:
        async with aiosqlite.connect(":memory:") as db:
            await db.execute("CREATE VIRTUAL TABLE atlas_probe USING fts5(content)")
            await db.execute("SELECT json_extract('{\"ok\":1}', '$.ok')")
    except sqlite3.DatabaseError as error:
        raise RuntimeError(f"SQLite {sqlite3.sqlite_version} must include FTS5 and JSON support. "
                           "Install Python linked against SQLite with both features enabled.") from error


@asynccontextmanager
async def open_database(path: Path):
    await check_sqlite()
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
                raise RuntimeError("Atlas requires SQLite WAL. Put ATLAS_DB_PATH on a writable local filesystem.")
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute("PRAGMA user_version") as cursor:
            version, = await cursor.fetchone()
        files = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
        if version > len(files):
            raise RuntimeError("Unsupported database schema version")
        for number, file in enumerate(files[version:], version + 1):
            if number == 55:
                # SQLite requires foreign key enforcement off outside a transaction
                # while replacing the parent table. Preserve every referencing row.
                if version == 0:
                    await db.execute("UPDATE installation SET state='unclaimed' WHERE id=1")
                await db.commit()
                await db.execute("PRAGMA foreign_keys=OFF")
                await db.execute("BEGIN IMMEDIATE")
                async with db.execute("PRAGMA user_version") as cursor:
                    if (await cursor.fetchone())[0] != 54:
                        raise RuntimeError("Concurrent database upgrade. Restart Atlas.")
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
            if number == 55:
                async with db.execute("PRAGMA foreign_key_check") as cursor:
                    if await cursor.fetchone():
                        raise RuntimeError("Ownership migration found invalid foreign keys")
                await db.commit()
                await db.execute("PRAGMA foreign_keys=ON")
                await db.execute("BEGIN IMMEDIATE")
        await db.commit()
        yield db
