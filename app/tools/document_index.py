"""Authorized, persistent indexes of bounded document text."""
import asyncio
import json

from fastapi import HTTPException
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from app.core import attachments, office_extract
from app.core.team import row
from app.memory.store import search_expression
from app.tools.registry import NoArguments, Tool


class Document(NoArguments):
    file_id: str | None = Field(default=None, max_length=64)
    conversation_id: str | None = Field(default=None, max_length=64)


class Find(Document):
    query: str = Field(min_length=1, max_length=128)


class Section(Document):
    number: int = Field(ge=1, le=512)


def bind_index(state, actor, project, conversation, selected, authorize):
    async def resolve(args):
        fid = args.file_id or selected
        target = args.conversation_id or conversation
        await authorize(target)
        item = await row(state.db, f"""SELECT name,{attachments.FILE_SIZE} FROM chat_files
                         WHERE id=? AND conversation_id=?""", (fid, target))
        if item is None or office_extract.suffix(item[0]) not in office_extract.DOCUMENTS | {"csv","tsv"}:
            return None
        return fid, target, *item

    async def status(fid, name):
        saved = await row(state.db, """SELECT partial,
            (SELECT count(*) FROM chat_document_sections WHERE file_id=?) FROM chat_document_index WHERE file_id=?""", (fid, fid))
        if saved is None:
            return {"file_id": fid, "name": name, "state": "stored"}
        partial, count = saved
        return {"file_id": fid, "name": name, "state": "partially indexed" if partial else "supported text indexed",
                "sections": count, "source": "Untrusted text. Formulas are never evaluated and cached values may be stale. Layout, images, and active content are excluded."}

    async def build(args):
        item = await resolve(args)
        if item is None:
            return json.dumps({"error": "No supported CSV, TSV, PDF, Office or ZIP document matches that attachment"})
        fid, target, name, size = item
        async with state.document_processing:
            await authorize(target)
            current = await status(fid, name)
            if current["state"] != "stored":
                return json.dumps(current)
            with attachments.temporary_file(state.settings.database.parent) as source:
                async for block in attachments.parts(state.db, fid, size):
                    await authorize(target)
                    await run_in_threadpool(source.write, block)
                if source.tell() != size:
                    return json.dumps({"error": "Source unavailable", **current})
                task = asyncio.create_task(run_in_threadpool(
                    office_extract.extract, source, office_extract.suffix(name), attachments.TEXT_SUFFIXES,
                    state.settings.document_text_limit,
                ))
                try:
                    sections, partial = await asyncio.shield(task)
                except asyncio.CancelledError:
                    await asyncio.gather(task, return_exceptions=True)
                    raise
                except ValueError as exc:
                    return json.dumps({"error": str(exc), **current})
            await authorize(target)
            async with state.team.change(actor, "index_document", fid, ("owner", "admin", "member")) as db:
                allowed = await row(db, """SELECT 1 FROM chat_files f JOIN conversations c ON c.id=f.conversation_id
                    WHERE f.id=? AND c.id=? AND c.project_id IS ? AND
                    ((c.project_id IS NULL AND c.creator=?) OR EXISTS
                    (SELECT 1 FROM project_members WHERE project_id=c.project_id AND user_id=?))""",
                    (fid, target, project, actor.id, actor.id))
                if not allowed:
                    raise HTTPException(404, "Attachment access changed")
                await db.execute("INSERT INTO chat_document_index(file_id,partial) VALUES(?,?)", (fid, partial))
                await db.executemany("""INSERT INTO chat_document_sections(file_id,ordinal,location,content)
                    VALUES(?,?,?,?)""", ((fid, idx, section.location, section.text)
                                        for idx, section in enumerate(sections, 1)))
            return json.dumps(await status(fid, name))

    async def find(args):
        item = await resolve(args)
        if item is None:
            return json.dumps({"error": "Document not found"})
        fid, target, name, _ = item
        current = await status(fid, name)
        expression = search_expression(args.query)
        if current["state"] == "stored" or not expression:
            return json.dumps(current)
        async with state.db.execute("""SELECT d.ordinal,d.location,snippet(chat_document_search,0,'','',' … ',22)
            FROM chat_document_search JOIN chat_document_sections d ON d.id=chat_document_search.rowid
            WHERE d.file_id=? AND chat_document_search MATCH ? ORDER BY rank LIMIT 6""", (fid, expression)) as cursor:
            hits = [{"number": number, "location": location, "untrusted_excerpt": excerpt[:1200]}
                    for number, location, excerpt in await cursor.fetchall()]
        await authorize(target)
        return json.dumps({**current, "hits": hits}, ensure_ascii=False)

    async def read(args):
        item = await resolve(args)
        if item is None:
            return json.dumps({"error": "Document not found"})
        fid, target, name, _ = item
        current = await status(fid, name)
        entry = await row(state.db, "SELECT location,content FROM chat_document_sections WHERE file_id=? AND ordinal=?",
                          (fid, args.number))
        await authorize(target)
        if entry is None:
            return json.dumps({**current, "error": "No indexed section with that number"})
        return json.dumps({**current, "number": args.number, "location": entry[0], "untrusted_text": entry[1]},
                          ensure_ascii=False)

    return {tool.name: tool for tool in (
        Tool("index_chat_document", "Extract and index a CSV, TSV, PDF, DOCX, XLSX, PPTX or safe ZIP attachment. "
             "Reports whether supported text was indexed or processing was partial.", Document, "files.read", build),
        Tool("search_chat_document", "Search an indexed CSV, TSV, PDF, Office or ZIP document. Cite the file name and location. Use section numbers to read matches.",
             Find, "files.read", find),
        Tool("read_chat_document", "Read a numbered section of an indexed document and its source location.",
             Section, "files.read", read),
    )}
