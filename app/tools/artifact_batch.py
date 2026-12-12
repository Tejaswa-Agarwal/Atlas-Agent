"""Stage generated chat files in anonymous temporary files until the reply commits."""
import asyncio
import codecs
from dataclasses import dataclass
import shutil
from typing import BinaryIO
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import Field
from starlette.concurrency import run_in_threadpool

from app.core.attachments import FILE_SIZE, PART_SIZE, TEXT_SUFFIXES, temporary_file
from app.core.team import row
from app.core.tool_policy import current_grants
from app.tools.document_sections import read_bytes
from app.tools import artifacts
from app.tools.registry import NoArguments, Tool

TEXT_NAME = r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}\.(?:txt|md)"
ZIP_NAME = r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}\.zip"


class Append(NoArguments):
    name: str = Field(pattern=f"^{TEXT_NAME}$")
    offset: int = Field(ge=0, le=100_000_000)
    content: str = Field(max_length=16000)
    complete: bool = False


class Copy(NoArguments):
    name: str = Field(pattern=f"^{TEXT_NAME}$")
    file_id: str = Field(max_length=64)
    conversation_id: str | None = Field(default=None, max_length=64)
    offset: int = Field(default=0, ge=0, le=100_000_000)
    start: int = Field(default=0, ge=0, le=50_000_000)
    end: int | None = Field(default=None, ge=0, le=50_000_000)
    complete: bool = True


class ExportIndexed(NoArguments):
    name: str = Field(pattern=f"^{TEXT_NAME}$")
    file_id: str = Field(max_length=64)
    conversation_id: str | None = Field(default=None, max_length=64)


class StorageLimit(Exception):
    pass


class Bundle(NoArguments):
    name: str = Field(pattern=f"^{ZIP_NAME}$")
    files: list[str] = Field(min_length=1, max_length=4)


@dataclass
class Staged:
    name: str
    file: BinaryIO
    size: int = 0
    complete: bool = False


class Batch:
    def __init__(self, directory, limit):
        self.directory = directory
        self.limit = limit
        self.files = {}

    def close(self):
        for item in self.files.values():
            item.file.close()

    def total(self):
        return sum(item.size for item in self.files.values())

    def add(self, name):
        item = Staged(name, temporary_file(self.directory))
        self.files[name.casefold()] = item
        return item

    async def create(self, draft):
        key = draft.name.casefold()
        if key in self.files or len(self.files) >= 4:
            return "Choose an unused filename. Atlas can stage up to four files per reply."
        try:
            content = await run_in_threadpool(artifacts.render, draft)
        except ImportError:
            return "This optional document format is unavailable on this installation. Choose a built-in format."
        except (ValueError, RecursionError):
            return "Invalid file content. Correct the content and try again."
        if len(content) + self.total() > self.limit:
            return "The generated files exceed the configured size limit."
        item = self.add(draft.name)
        await run_in_threadpool(item.file.write, content)
        item.size = len(content)
        item.complete = True
        return f"Staged {draft.name}. Atlas attaches it to the reply when generation completes."

    async def append(self, args):
        key = args.name.casefold()
        item = self.files.get(key)
        size = item.size if item else 0
        if (item and item.complete) or args.offset != size:
            return f"Cannot append at byte {args.offset}. The current size is {size} bytes."
        if item is None and len(self.files) >= 4:
            return "Atlas can stage up to four files per reply."
        if "\x00" in args.content:
            return "Text chunks must not contain null bytes."
        binary = args.content.encode("utf-8")
        if self.total() + len(binary) > self.limit:
            return "This chunk would exceed the configured generated-file limit."
        item = item or self.add(args.name)
        await run_in_threadpool(item.file.write, binary)
        item.size += len(binary)
        item.complete = args.complete
        return (f"{item.name} is complete at {item.size} bytes and will attach with the reply."
                if item.complete else f"{item.name} has {item.size} bytes staged. Append at offset {item.size}.")

    def copy_tool(self, state, actor, project, conversation):
        async def copy(args):
            target = args.conversation_id or conversation

            async def allowed():
                await state.team.tool_conversation(actor.id, project, conversation, target)
                return {"files.read", "files.propose"} <= await current_grants(state, actor, project)

            if not await allowed():
                return "Attachment and generated-file permissions are required."
            source = await row(state.db, f"""SELECT name,size,{FILE_SIZE} FROM chat_files
                WHERE id=? AND conversation_id=?""", (args.file_id, target))
            if not source or source[0].rsplit(".", 1)[-1].lower() not in TEXT_SUFFIXES:
                return "No supported text attachment matches that ID."
            start = args.start
            end = source[2] if args.end is None else min(source[2], args.end)
            if start >= end:
                return "The source byte range is empty."
            item = self.files.get(args.name.casefold())
            size = item.size if item else 0
            if (item is not None and item.complete) or args.offset != size:
                return f"Cannot append there. The current size is {size} bytes."
            if item is None and len(self.files) >= 4:
                return "Atlas can stage up to four files per reply."
            if self.total() + end - start > self.limit:
                return "The copy would exceed the configured generated-file limit."
            item = item or self.add(args.name)
            validator = codecs.getincrementaldecoder("utf-8")()
            try:
                for cursor in range(start, end, PART_SIZE):
                    if not await allowed():
                        raise ValueError("Attachment permissions changed")
                    block = await read_bytes(state.db, args.file_id, source[1] is None, cursor, min(cursor + PART_SIZE, end))
                    if len(block) != min(PART_SIZE, end - cursor):
                        raise ValueError("Attachment unavailable")
                    validator.decode(block)
                    await run_in_threadpool(item.file.write, block)
                validator.decode(b"", final=True)
                if not await allowed():
                    raise ValueError("Attachment permissions changed")
            except ValueError:
                await run_in_threadpool(item.file.seek, size)
                await run_in_threadpool(item.file.truncate)
                return "The copy failed. Use a UTF-8-aligned range and verify attachment access."
            item.size = size + end - start
            item.complete = args.complete
            return f"{item.name} has {item.size} bytes staged. " + ("It will attach with the reply." if item.complete else
                                                                  f"Append at offset {item.size}.")
        return Tool("copy_chat_text", "Copy all or part of an authorized text attachment into a staged TXT or Markdown file. "
                    "Preserves the source; use UTF-8 byte offsets to combine existing text with new chunks.",
                    Copy, "files.propose", copy)

    def export_tool(self, state, actor, project, conversation):
        async def export(args):
            target = args.conversation_id or conversation
            await state.team.tool_conversation(actor.id, project, conversation, target)
            if not {"files.read", "files.propose"} <= await current_grants(state, actor, project):
                return "Attachment and generated-file permissions are required."
            key = args.name.casefold()
            if key in self.files or len(self.files) >= 4:
                return "Choose an unused filename. Atlas can stage up to four files per reply."
            saved = await row(state.db, """SELECT i.partial FROM chat_document_index i
                JOIN chat_files f ON f.id=i.file_id WHERE f.id=? AND f.conversation_id=?""",
                (args.file_id, target))
            if saved is None:
                return "Index an authorized document before exporting its text."
            remaining = self.limit - self.total()
            with temporary_file(self.directory) as preview:
                async with state.db.execute("""SELECT location,content FROM chat_document_sections
                    WHERE file_id=? ORDER BY ordinal""", (args.file_id,)) as cursor:
                    while (section := await cursor.fetchone()) is not None:
                        location, text = section
                        chunk = f"{location}\n{text}\n\n".encode("utf-8")
                        remaining -= len(chunk)
                        if remaining < 0:
                            return "The export would exceed the configured generated-file limit."
                        await run_in_threadpool(preview.write, chunk)
                await state.team.tool_conversation(actor.id, project, conversation, target)
                if not {"files.read", "files.propose"} <= await current_grants(state, actor, project):
                    return "Attachment access changed before the export was staged."
                item = self.add(args.name)
                item.size = preview.tell()
                await run_in_threadpool(preview.seek, 0)
                await run_in_threadpool(shutil.copyfileobj, preview, item.file, PART_SIZE)
                item.complete = True
            scope = "partial indexed text" if saved[0] else "supported indexed text"
            return f"Staged {item.name} from {scope}. It will attach with the reply."

        return Tool("export_chat_document_text", "Convert an authorized indexed PDF, Office or ZIP document to TXT or Markdown "
                    "with its section references. Exports the indexed text, which may be partial.", ExportIndexed,
                    "files.propose", export)

    async def bundle(self, args):
        names = [name.casefold() for name in args.files]
        if len(set(names)) != len(names) or any(key not in self.files or not self.files[key].complete for key in names):
            return "List distinct, completed staged files to package."
        if args.name.casefold() in self.files or len(self.files) >= 4:
            return "Choose an unused filename. Atlas can stage up to four files per reply."
        item = self.add(args.name)

        def package():
            with ZipFile(item.file, "w", ZIP_DEFLATED) as archive:
                for key in names:
                    source = self.files[key]
                    source.file.seek(0)
                    with archive.open(source.name, "w") as outgoing:
                        shutil.copyfileobj(source.file, outgoing, PART_SIZE)
            return item.file.tell()

        task = asyncio.create_task(run_in_threadpool(package))
        try:
            item.size = await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.gather(task, return_exceptions=True)
            raise
        if self.total() > self.limit:
            item.file.close()
            self.files.pop(args.name.casefold())
            return "The ZIP would exceed the configured size limit for this reply."
        item.complete = True
        return f"Staged {item.name} with {len(names)} files. It will attach with the reply."

    async def persist(self, db, rid, storage_limit):
        required = sum(item.size for item in self.files.values() if item.complete)
        used, = await row(db, "SELECT coalesce(sum(coalesce(size,length(content))),0) FROM chat_artifacts")
        if used + required > storage_limit:
            raise StorageLimit
        for item in self.files.values():
            if not item.complete:
                continue
            fid = uuid4().hex
            await db.execute("INSERT INTO chat_artifacts(id,run_id,name,content,size) VALUES(?,?,?,X'',?)",
                             (fid, rid, item.name, item.size))
            await run_in_threadpool(item.file.seek, 0)
            for part in range((item.size + PART_SIZE - 1) // PART_SIZE):
                content = await run_in_threadpool(item.file.read, PART_SIZE)
                await db.execute("INSERT INTO chat_artifact_parts(artifact_id,part,content) VALUES(?,?,?)",
                                 (fid, part, content))

    def tools(self):
        return {tool.name: tool for tool in (
            Tool("create_chat_file", "Attach TXT, Markdown, CSV, TSV, JSON, YAML, plain XML, static HTML (formatting tags without attributes), Word, PDF, XLSX or PPTX to the reply. "
                 "Rich formats may need optional dependencies. Use plain text for Word/PDF, CSV rows for XLSX, "
                 "or blank-line-separated blocks with a title on the first line of each PPTX slide."+artifacts.report.HELP, artifacts.Draft, "files.propose", self.create),
            Tool("append_chat_file", "Build a TXT or Markdown download in UTF-8 chunks. Use byte offset zero first. "
                 "Set complete=true on the final chunk. Only completed files publish with the reply.",
                 Append, "files.propose", self.append),
            Tool("zip_chat_files", "Package completed staged files into a ZIP for this reply.",
                 Bundle, "files.propose", self.bundle),
        )}


async def stream(db, fid, size, authorize):
    from fastapi import HTTPException

    for part in range((size + PART_SIZE - 1) // PART_SIZE):
        try:
            await authorize()
        except HTTPException:
            return
        found = await row(db, "SELECT content FROM chat_artifact_parts WHERE artifact_id=? AND part=?", (fid, part))
        if found is None:
            return
        yield found[0]
