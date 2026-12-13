"""Exercise real SQLite WAL contention without a running scheduler."""
import asyncio
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.database.store import open_database
from app.workers.queue import Queue


@pytest.mark.parametrize("release_reader", [True, False])
def test_queue_snapshot_retry(tmp_path, release_reader):
    async def check():
        path = tmp_path / "queue.sqlite"
        async with open_database(path) as db:
            queue = Queue(SimpleNamespace(db=db))
            queue.claim = AsyncMock(return_value=None)
            reader = await db.execute("SELECT name FROM sqlite_master")
            await reader.fetchone()
            writer = sqlite3.connect(path)
            try:
                with writer:
                    writer.execute("INSERT INTO users(id,name,role) VALUES('sample','Sample','member')")
            finally:
                writer.close()
            # Establish that the test actually has a stale snapshot.
            with pytest.raises(sqlite3.OperationalError) as failure:
                await db.execute("UPDATE users SET name=name WHERE id='sample'")
            assert failure.value.sqlite_errorcode == sqlite3.SQLITE_BUSY_SNAPSHOT
            if release_reader:
                task = asyncio.create_task(queue.tick())
                await asyncio.sleep(0.01)
                await reader.close()
                await task
            else:
                with pytest.raises(sqlite3.OperationalError) as failure:
                    await asyncio.wait_for(queue.tick(), 1)
                assert failure.value.sqlite_errorcode == sqlite3.SQLITE_BUSY_SNAPSHOT
                queue.claim.assert_not_awaited()
                await reader.close()
                await queue.tick()
            queue.claim.assert_awaited_once_with("agent")

    asyncio.run(check())
