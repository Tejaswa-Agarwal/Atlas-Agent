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
    elif data.action in ("pdf", "edit", "illustrate", "resize") or (data.action=="convert" and sources[0][1].lower().endswith(".xlsx")):
        await transform(queue, data, sources, stack, emit)
    elif data.action in ("slide","convert"):
        from app.workers.office_render import render
        await render(queue, data, sources, stack, emit)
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


async def transform(queue, data, sources, stack, emit):
    import asyncio
    from importlib.util import find_spec
    import os
    import sys

    resize = data.action=="resize"
    picture = data.action=="illustrate"
    spreadsheet = data.action=="convert"
    editing = data.action == "edit"
    kind = sources[0][1].lower().split(".")[-1] if editing else "pdf"
    if editing and (len(sources)!=1 or kind not in ("docx","pptx","xlsx") or not data.target
                    or (kind=="xlsx" and not data.sheet)):
        raise HTTPException(422, "Choose a single Office document and specify a target")
    if spreadsheet:
        if len(sources)!=1:
            raise HTTPException(422,"Choose one workbook")
        kind = "xlsx"
    dependency = "reportlab" if spreadsheet else "lxml" if editing else "pypdf"
    ordered = sorted(sources, key=lambda item: data.files.index(item[0]))
    if picture:
        ordered.sort(key=lambda item: bool(attachments.image_mime(item[1])))
        kind = ordered[0][1].lower().split(".")[-1]
        if len(ordered)!=2 or kind not in ("pptx","docx") or not attachments.image_mime(ordered[1][1]):
            raise HTTPException(422,"Choose a Word document or presentation and one JPEG or PNG")
        dependency = kind
    if resize:
        if len(sources)!=1 or not attachments.image_mime(sources[0][1]) or not attachments.image_mime(data.name or ""):
            raise HTTPException(422,"Select one JPEG or PNG and use a .jpg or .png output name")
        dependency = "PIL"
    if find_spec(dependency) is None or os.name != "posix":
        raise HTTPException(503, "Editing requires a POSIX controller and requirements-documents.txt")
    if not data.name or not resize and not data.name.lower().endswith(".pdf" if spreadsheet else "."+kind):
        raise HTTPException(422, "Use the original file extension")
    attachments.upload_format(data.name)
    limit = min(queue.state.settings.attachment_limit_bytes, 24 << 20)
    if sum(size for _, _, size in sources) > limit or len(sources) > 10:
        raise HTTPException(413, "Choose up to ten files within the 24 MiB and upload limits")
    if data.pages and len(data.pages) != len(sources):
        raise HTTPException(422, "Specify one page selection per file")

    def temporary():
        return stack.enter_context(attachments.temporary_file(queue.state.team.path.parent))

    output = temporary()
    descriptors = [output.fileno()]
    for fid, name, size in ordered:
        if not (picture or resize) and not name.lower().endswith("."+kind):
            raise HTTPException(422, "Choose PDF files only")
        source = temporary()
        await library_zip.transfer(queue.db, fid, size, source)
        source.seek(0)
        descriptors.append(source.fileno())
    ranges = data.pages or [""] * len(sources)
    module = "app.core.office_edit" if editing else "app.core.pdf_pages"
    if spreadsheet:
        module = "app.core.sheet_pdf"
    if picture:
        module = "app.core.illustrate"
    params = json.dumps([kind,data.target,data.value,data.sheet]).encode() if editing else b""
    option = kind if picture else json.dumps(ranges)
    if resize:
        module = "app.core.image_copy"
        option = f"{data.edge}:"+attachments.image_mime(data.name).split("/")[1]
    child = await asyncio.create_subprocess_exec(
        sys.executable, "-m", module, str(limit), str(output.fileno()), option,
        *map(str, descriptors[1:]), pass_fds=descriptors, env={"PYTHONPATH":os.getenv("PYTHONPATH","")},
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        await asyncio.wait_for(child.communicate(params), 12)
        if child.returncode:
            if picture or resize:
                raise HTTPException(422,"Check the document template, external links and static image limit of 16 megapixels")
            if spreadsheet:
                raise HTTPException(422,"Choose a valid workbook within 512 sections and 60,000 Western text characters")
            if editing:
                raise HTTPException(422, "Check the text or existing non-formula cell, package safety and size limits")
            raise HTTPException(422, "Check PDF page numbers, encryption, document integrity and size limits")
    except asyncio.TimeoutError as exc:
        raise HTTPException(408, "Document processing deadline reached") from exc
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()
    await emit(data.name, output, os.fstat(output.fileno()).st_size)
