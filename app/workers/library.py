"""Restartable library jobs. Unpublished files die with their file descriptors."""
from contextlib import ExitStack
import json
import time

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.api import library
from app.core import attachments
from app.core.team import row
from app.tools import library_zip


async def process(queue, job):
    try:
        with ExitStack() as stack:
            await execute(queue, job, stack)
    except HTTPException as exc:
        await queue.finish(job, error=str(exc.detail))
    except Exception:
        await queue.finish(job, error="File processing failed. Check source files, storage and permissions.")


async def execute(queue, job, stack):
    state = queue.state
    spec = json.loads(job["spec"])
    data = library.Batch.model_validate(spec["library_batch"])
    pid = job["project_id"]
    actor = await state.team.access(job["owner_id"], pid)
    actor.require(*library.WRITERS)
    staged = []

    async def validate(db):
        await state.team.access(actor.id, pid, db=db)
        sources = await library.selected_sources(db, state, actor, pid, data)
        if sorted(map(list, sources)) != spec["sources"]:
            raise HTTPException(409, "Source files changed. Refresh Files and try again.")
        return sources

    async def emit(name, source, size):
        await queue.require_lease(job)
        target = stack.enter_context(attachments.temporary_file(state.team.path.parent))
        source.seek(0)
        while block := await run_in_threadpool(source.read, attachments.PART_SIZE):
            await run_in_threadpool(target.write, block)
        if target.tell() != size:
            raise HTTPException(409, "Incomplete archive output")
        staged.append((name, target, size))

    await queue.require_lease(job)
    await queue.db.execute("""UPDATE jobs SET progress=? WHERE id=? AND lease=? AND status='running'""",
                           ("Preparing library "+data.action, job["id"], job["lease"]))
    sources = await validate(queue.db)
    args = (queue.db, state, actor, pid, data.destination, sources)
    if data.action == "zip":
        await library_zip.pack(*args, data.name, emit=emit)
    elif data.action == "extract":
        await library_zip.unpack(*args, emit=emit)
    elif data.action != "copy":
        raise HTTPException(422, "Unsupported library operation")

    async with state.team.change(actor, "library_"+data.action, job["id"], library.WRITERS) as db:
        sources = await validate(db)
        key = (actor.id, data.request_id)
        previous = await row(db, "SELECT fingerprint FROM library_operations WHERE actor=? AND request_id=?", key)
        if previous and previous[0] != spec["fingerprint"]:
            raise HTTPException(409, "Request ID already used")
        if not previous:
            if data.action == "copy":
                await library.apply_files(db, actor, pid, data, sources)
            else:
                await attachments.check_storage(db, state.settings, sum(size for _, _, size in staged))
                for name, target, size in staged:
                    await library_zip.save(db, actor, pid, data.destination, name, target, size, state.settings)
            await db.execute("INSERT INTO library_operations VALUES(?,?,?)", (*key, spec["fingerprint"]))
        now = int(time.time())
        updated = await row(db, """UPDATE jobs SET status='succeeded',progress='Files ready',finished_at=?
            WHERE id=? AND lease=? AND status='running' AND deadline>? RETURNING id""",
                            (now, job["id"], job["lease"], now))
        if not updated:
            raise HTTPException(409, "Task cancelled or expired")
