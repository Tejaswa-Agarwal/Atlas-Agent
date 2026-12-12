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
    elif data.action == "pdf":
        await pdf_pages(queue, data, sources, stack, emit)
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


async def pdf_pages(queue, data, sources, stack, emit):
    import asyncio
    from importlib.util import find_spec
    import os
    import sys

    if find_spec("pypdf") is None or os.name != "posix":
        raise HTTPException(503, "PDF editing requires a POSIX controller and requirements-documents.txt")
    if not data.name or not data.name.lower().endswith(".pdf"):
        raise HTTPException(422, "Choose a PDF filename")
    attachments.upload_format(data.name)
    limit = min(queue.state.settings.attachment_limit_bytes, 24 << 20)
    if sum(size for _, _, size in sources) > limit or len(sources) > 10:
        raise HTTPException(413, "Choose up to ten PDFs within the 24 MiB and upload limits")
    if data.pages and len(data.pages) != len(sources):
        raise HTTPException(422, "Specify one page selection per file")

    def temporary():
        return stack.enter_context(attachments.temporary_file(queue.state.team.path.parent))

    output = temporary()
    descriptors = [output.fileno()]
    for fid, name, size in sorted(sources, key=lambda item: data.files.index(item[0])):
        if not name.lower().endswith(".pdf"):
            raise HTTPException(422, "Choose PDF files only")
        source = temporary()
        await library_zip.transfer(queue.db, fid, size, source)
        source.seek(0)
        descriptors.append(source.fileno())
    ranges = data.pages or [""] * len(sources)
    child = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "app.core.pdf_pages", str(limit), str(output.fileno()), json.dumps(ranges),
        *map(str, descriptors[1:]), pass_fds=descriptors, env={"PYTHONPATH":os.getenv("PYTHONPATH","")},
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        if await asyncio.wait_for(child.wait(), 12):
            raise HTTPException(422, "Check PDF page numbers, encryption, document integrity and size limits")
    except asyncio.TimeoutError as exc:
        raise HTTPException(408, "PDF processing deadline reached") from exc
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()
    await emit(data.name, output, os.fstat(output.fileno()).st_size)
