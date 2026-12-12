"""Authorized, persistent indexes of bounded document text."""
import asyncio
import json
import re
from decimal import Decimal, localcontext
from statistics import median
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, model_validator
from starlette.concurrency import run_in_threadpool

from app.core import attachments, office_extract
from app.core.team import row
from app.memory.store import search_expression
from app.tools.registry import NoArguments, Tool


class Document(NoArguments):
    file_id: str | None = Field(default=None, max_length=64)
    conversation_id: str | None = Field(default=None, max_length=64)


class Index(Document):
    ocr: bool = False
    tables: bool = False


class Find(Document):
    query: str = Field(min_length=1, max_length=128)


class Column(Document):
    worksheet: str | None = Field(default=None,min_length=1,max_length=64)
    order: Literal["ascending","descending"] | None = None
    top: int = Field(default=10,ge=1,le=25)
    column: int = Field(ge=1, le=256)
    header: bool
    filter_column: int | None = Field(default=None, ge=1, le=256)
    equals: str | None = Field(default=None, max_length=256)

    @model_validator(mode="after")
    def complete_filter(self):
        if (self.filter_column is None) != (self.equals is None):
            raise ValueError("Specify both filter_column and equals")
        return self


class Section(Document):
    number: int | None = Field(default=None, ge=1, le=512)
    page: int | None = Field(default=None, ge=1, le=100)
    slide: int | None = Field(default=None, ge=1, le=10000)
    part: int = Field(default=1, ge=1, le=512)

    @model_validator(mode="after")
    def single_source(self):
        if sum(value is not None for value in (self.number, self.page, self.slide)) != 1:
            raise ValueError("Specify one section number, PDF page or slide")
        if self.number and self.part != 1:
            raise ValueError("Part applies only to page or slide lookup")
        return self


def bind_index(state, actor, project, conversation, selected, authorize):
    async def resolve(args):
        fid = args.file_id or selected
        target = args.conversation_id or conversation
        await authorize(target)
        item = await row(state.db, f"""SELECT name,{attachments.FILE_SIZE} FROM chat_files
                         WHERE id=? AND conversation_id=?""", (fid, target))
        if item is None or office_extract.suffix(item[0]) not in office_extract.DOCUMENTS | office_extract.STRUCTURED | {"csv","tsv"}:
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
            return json.dumps({"error": "No supported JSON, YAML, XML, HTML, Markdown, CSV, TSV, PDF, Office or ZIP document matches that attachment"})
        fid, target, name, size = item
        async with state.document_processing:
            await authorize(target)
            current = await status(fid, name)
            advanced = getattr(args,"ocr",False) or getattr(args,"tables",False)
            if advanced and office_extract.suffix(name)!="pdf":
                return json.dumps({"error":"OCR and table detection are PDF options"})
            if current["state"] != "stored" and not advanced:
                return json.dumps(current)
            with attachments.temporary_file(state.settings.database.parent) as source:
                async for block in attachments.parts(state.db, fid, size):
                    await authorize(target)
                    await run_in_threadpool(source.write, block)
                if source.tell() != size:
                    return json.dumps({"error": "Source unavailable", **current})
                limit = state.settings.document_text_limit
                operation = ((office_extract.extract_pdf,source,limit,args.ocr,args.tables) if advanced else
                             (office_extract.extract,source,office_extract.suffix(name),attachments.TEXT_SUFFIXES,limit))
                task = asyncio.create_task(run_in_threadpool(*operation))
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
                if advanced:
                    await db.execute("DELETE FROM chat_document_sections WHERE file_id=?",(fid,))
                    await db.execute("DELETE FROM chat_document_index WHERE file_id=?",(fid,))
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
        if args.number:
            entry = await row(state.db, """SELECT ordinal,location,content,1 FROM chat_document_sections
                WHERE file_id=? AND ordinal=?""", (fid, args.number))
        else:
            expected = "pdf" if args.page else "pptx"
            if office_extract.suffix(name) != expected:
                return json.dumps({**current, "error": "Location does not match document type"})
            location = f"Page {args.page}" if args.page else f"Slide {args.slide}"
            entry = await row(state.db, """SELECT ordinal,location,content,count(*) OVER ()
                FROM chat_document_sections WHERE file_id=? AND location=?
                ORDER BY ordinal LIMIT 1 OFFSET ?""", (fid, location, args.part-1))
        await authorize(target)
        if entry is None:
            return json.dumps({**current, "error": "No indexed text for that section, location or part"})
        number, location, content, count = entry
        return json.dumps({**current, "number": number, "location": location, "part": args.part,
                           "indexed_parts": count, "untrusted_text": content}, ensure_ascii=False)

    async def summarize(args):
        item = await resolve(args)
        if item is None or office_extract.suffix(item[2]) not in {"csv", "tsv","xlsx"}:
            return json.dumps({"error": "Select a CSV, TSV or XLSX attachment"})
        fid, target, name, size = item
        current = await status(fid, name)
        if current["state"] != "supported text indexed":
            return json.dumps({**current, "error": "A complete record index is required for totals"})
        records = []
        if office_extract.suffix(name)=="xlsx":
            if not args.worksheet:
                return json.dumps({"error":"Specify the exact worksheet name"})
            def letter(number):
                return (chr(64+(number-1)//26) if number>26 else "")+chr(65+(number-1)%26)
            columns = [letter(args.column),letter(args.filter_column or args.column)]
            async with state.document_processing:
                with attachments.temporary_file(state.settings.database.parent) as source:
                    async for block in attachments.parts(state.db,fid,size):
                        await authorize(target)
                        await run_in_threadpool(source.write,block)
                    if source.tell()!=size:
                        return json.dumps({"error":"Source unavailable"})
                    try:
                        records = await run_in_threadpool(office_extract.sheet_records,source,args.worksheet,columns)
                    except ValueError:
                        return json.dumps({"error":"Check worksheet name, cell addresses and record limits"})
        else:
            async with state.db.execute("""SELECT location,content FROM chat_document_sections
                WHERE file_id=? ORDER BY ordinal""",(fid,)) as cursor:
                async for location,content in cursor:
                    cells = json.loads(content)
                    records.append((location,[cells[n-1] if n<=len(cells) else "" for n in
                                              (args.column,args.filter_column or args.column)]))
        values = []
        ranked = []
        excluded = missing = invalid = 0
        for location,(raw,key) in records[int(args.header):]:
            if args.filter_column and key!=args.equals:
                excluded += 1
                continue
            value = raw.strip()
            if not value:
                missing += 1
            elif re.fullmatch(r"[+-]?[0-9]{1,24}(?:[.][0-9]{1,16})?", value):
                values.append(Decimal(value))
                ranked.append((location,values[-1]))
            else:
                invalid += 1
        await authorize(target)
        result = {**current, "column":args.column, "header_skipped":args.header,
                  "filtered_out":excluded, "missing":missing, "non_numeric_or_unsupported":invalid,
                  "numeric_count":len(values)}
        if args.order:
            ranked.sort(key=lambda pair:pair[1],reverse=args.order=="descending")
            result["ranked"] = [{"location":loc,"value":val} for loc,val in ranked[:args.top]]
        if values:
            with localcontext() as context:
                context.prec = 48
                total = sum(values)
                result.update(minimum=min(values), maximum=max(values), total=total,
                              mean=total/len(values), median=median(values))
        return json.dumps(result, default=str)

    return {tool.name: tool for tool in (
        Tool("summarize_chat_column", "Calculate and optionally rank numeric values for fully indexed CSV, TSV or XLSX (specify worksheet). Formulas excluded. "
             "Use 1-based columns, state whether a header exists, optionally filter exact text. "
             "Report missing and unsupported counts with results.", Column, "files.read", summarize),
        Tool("index_chat_document", "Extract and index a JSON, YAML, XML, HTML, Markdown, CSV, TSV, PDF, DOCX, XLSX, PPTX or safe ZIP attachment. "
             "Optional PDF ocr reads image-only pages 1-3, tables detects ruled tables on pages 1-10. These options rebuild the index.", Index, "files.read", build),
        Tool("search_chat_document", "Search an indexed JSON, YAML, XML, HTML, Markdown, CSV, TSV, PDF, Office or ZIP document. Cite the file name and location. Use section numbers to read matches.",
             Find, "files.read", find),
        Tool("read_chat_document", "Read by section number, PDF page or slide. For long pages or slides request each indexed part starting at 1.",
             Section, "files.read", read),
    )}
