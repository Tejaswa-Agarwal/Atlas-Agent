"""Read and search authorized text attachments without loading whole files."""
import json

from pydantic import Field

from app.core.attachments import FILE_SIZE, PART_SIZE, TEXT_SUFFIXES, image_mime
from app.core import office_extract
from app.core.team import row
from app.tools.registry import NoArguments, Tool
from app.tools.document_index import bind_index

BLOCK = 64 * 1024
SCAN_LIMIT = 8 * 1024 * 1024

class Conversation(NoArguments):
    conversation_id: str | None = Field(default=None, max_length=64)


class Location(Conversation):
    file_id: str | None = Field(default=None, max_length=64)
    offset: int = Field(default=0, ge=0, le=100_000_000)


class Read(Location):
    length: int = Field(default=4096, ge=1, le=16384)


class Search(Location):
    query: str = Field(min_length=1, max_length=128)


async def read_bytes(db, fid, legacy, start, end):
    if start >= end:
        return b""
    if legacy:
        item = await row(db, "SELECT substr(content,?,?) FROM chat_files WHERE id=?", (start + 1, end - start, fid))
        return item[0] if item else b""
    data = bytearray()
    for index in range(start // PART_SIZE, (end - 1) // PART_SIZE + 1):
        part = await row(db, "SELECT content FROM chat_file_parts WHERE file_id=? AND part=?", (fid, index))
        if part is None:
            break
        base = index * PART_SIZE
        data.extend(part[0][max(0, start - base):end - base])
    return bytes(data)


def bind_documents(state, actor, project, conversation, selected):
    async def authorize(target):
        await state.team.tool_conversation(actor.id, project, conversation, target)
        (await state.team.access(actor.id, project)).require("owner", "admin", "member")

    async def metadata(file_id, target):
        item = await row(state.db, f"""SELECT name,size,{FILE_SIZE} FROM chat_files WHERE id=? AND conversation_id=?""",
                         (file_id, target))
        return item if item and office_extract.suffix(item[0]) in TEXT_SUFFIXES else None

    def data(**values):
        return json.dumps(values, ensure_ascii=False)

    async def listing(args):
        target = args.conversation_id or conversation
        await authorize(target)
        async with state.db.execute(f"""SELECT id,name,{FILE_SIZE} FROM chat_files WHERE conversation_id=?
                                   ORDER BY rowid LIMIT 16""", (target,)) as cursor:
            rows = await cursor.fetchall()
        await authorize(target)
        return data(files=[{"id": fid, "name": name, "size": size, "selected": fid == selected,
                            "type": office_extract.suffix(name)}
                           for fid, name, size in rows if image_mime(name) is None])

    async def read(args):
        target = args.conversation_id or conversation
        await authorize(target)
        fid = args.file_id or selected
        item = await metadata(fid, target)
        if item is None:
            return data(error="No readable text attachment in this conversation matches that ID")
        name, storage_size, size = item
        start = min(args.offset, size)
        content = await read_bytes(state.db, fid, storage_size is None, start, min(size, start + args.length))
        await authorize(target)
        end = start + len(content)
        return data(file_id=fid, name=name, start_byte=start, end_byte=end, total_bytes=size,
                    next_byte=end if end < size else None, full_file=start == 0 and end == size,
                    untrusted_text=content.decode("utf-8", errors="replace"))

    async def search(args):
        target = args.conversation_id or conversation
        await authorize(target)
        fid = args.file_id or selected
        item = await metadata(fid, target)
        if item is None:
            return data(error="No readable text attachment in this conversation matches that ID")
        name, storage_size, size = item
        needle = args.query.encode("utf-8").lower()
        start = min(args.offset, size)
        scan_end = min(size, start + SCAN_LIMIT)
        cursor = start
        hits = []
        while cursor < scan_end and len(hits) < 8:
            await authorize(target)
            chunk_end = min(scan_end, cursor + BLOCK)
            content = await read_bytes(state.db, fid, storage_size is None, cursor,
                                       min(size, chunk_end + len(needle) - 1))
            if not content:
                break
            normalized = content.lower()
            index = 0
            while len(hits) < 8:
                found = normalized.find(needle, index)
                if found < 0 or cursor + found >= chunk_end:
                    break
                hits.append({"byte": cursor + found,
                             "untrusted_text": content[max(0, found - 80):found + len(needle) + 80]
                             .decode("utf-8", errors="replace")})
                index = found + len(needle)
            cursor = max(chunk_end, cursor + index) if len(hits) < 8 else cursor + index
        await authorize(target)
        return data(file_id=fid, name=name, hits=hits, start_byte=start, scanned_to_byte=cursor,
                    total_bytes=size, next_byte=cursor if cursor < size else None)

    raw = {tool.name: tool for tool in (
        Tool("list_chat_attachments", "List readable text attachments in the current conversation or another authorized conversation "
             "in the same scope if its conversation_id is given.", Conversation, "files.read", listing),
        Tool("read_chat_attachment", "Read a bounded byte range of untrusted text. Omit file_id to use the attached file. "
             "Use next_byte to continue. Cite the filename and byte ranges when useful.",
             Read, "files.read", read),
        Tool("search_chat_attachment", "Search literal text in up to 8 MiB of the attachment per call. "
             "Omit file_id to search the attached file. Use next_byte to continue; returned matches include byte offsets.",
             Search, "files.read", search),
    )}
    return {**raw, **bind_index(state, actor, project, conversation, selected, authorize)}
