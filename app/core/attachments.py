"""Bounded storage and provider input for conversation attachments."""
import asyncio
import codecs
import re
from tempfile import TemporaryFile

from fastapi import HTTPException
from starlette.requests import ClientDisconnect
from starlette.concurrency import run_in_threadpool

from app.core.team import row
from app.core import image_preview, office_extract
from app.providers.capabilities import IMAGE_MIME

MAX_UPLOAD = 50_000_000
PART_SIZE = 256 * 1024
TEXT_SUFFIXES = {
    "txt", "md", "csv", "tsv", "xml", "json", "py", "js", "ts", "jsx", "tsx", "go", "rs", "java",
    "sql", "yaml", "yml", "toml", "html", "css", "sh", "c", "cpp", "h",
}

TEXT_CONTEXT = 64 * 1024
IMAGE_CONTEXT = 1024 * 1024
FILE_SIZE = "coalesce(size,length(content))"


def image_mime(name):
    return IMAGE_MIME.get(name.rsplit(".", 1)[-1].lower())


def upload_format(name):
    suffix = office_extract.suffix(name)
    document = suffix if suffix in office_extract.DOCUMENTS else None
    if not re.fullmatch(r"[\w .-]+\.[a-z]+", name, re.I) or (
        suffix not in TEXT_SUFFIXES and not image_mime(name) and not document
    ):
        raise HTTPException(422, "Choose a supported text, source code, Office, PDF, ZIP, PNG or JPEG file")
    return document


async def check_storage(db, settings, size):
    used, = await row(db, f"""SELECT coalesce(sum({FILE_SIZE}),0)
        + (SELECT coalesce(sum(size),0) FROM library_files) FROM chat_files""")
    if used + size > settings.attachment_storage_bytes:
        raise HTTPException(413, "Attachment and saved file storage quota reached")


async def stage(request, file, mime, *, document=None, maximum=MAX_UPLOAD):
    try:
        return await stage_blocks(request.stream(),file,mime,document=document,maximum=maximum)
    except ClientDisconnect:
        raise HTTPException(499,"Upload interrupted before completion") from None


async def stage_blocks(blocks, file, mime, *, document, maximum):
    decoder = None if mime or document else codecs.getincrementaldecoder("utf-8")()
    size = 0
    header = b""
    try:
        async for chunk in blocks:
            size += len(chunk)
            if size > maximum:
                raise HTTPException(413, f"Attachment exceeds the configured limit of {maximum:,} bytes")
            for offset in range(0, len(chunk), PART_SIZE):
                part = chunk[offset:offset + PART_SIZE]
                if decoder:
                    decoder.decode(part)
                elif len(header) < 8:
                    header += part[:8 - len(header)]
                await run_in_threadpool(file.write, part)
        if decoder:
            decoder.decode(b"", final=True)
        elif document == "pdf":
            if not header.startswith(b"%PDF-"):
                raise HTTPException(422, "Expected a PDF document")
        elif document:
            if not header.startswith((b"PK\x03\x04", b"PK\x05\x06")):
                raise HTTPException(422, "Expected a ZIP-based document")
        elif not header.startswith(b"\x89PNG\r\n\x1a\n" if mime == "image/png" else b"\xff\xd8\xff"):
            raise HTTPException(422, "Unexpected image format")
    except UnicodeDecodeError:
        raise HTTPException(422, "Expected UTF-8 text") from None
    await run_in_threadpool(file.seek, 0)
    return size


def temporary_file(directory):
    # Unlinked on Linux. A cancelled request or process restart leaves no orphaned file.
    return TemporaryFile(dir=directory)


async def store_parts(db, fid, file, size, *, library=False):
    table = "library_parts" if library else "chat_file_parts"
    for index in range((size + PART_SIZE - 1) // PART_SIZE):
        part = await run_in_threadpool(file.read, PART_SIZE)
        await db.execute(f"INSERT INTO {table}(file_id,part,content) VALUES(?,?,?)", (fid, index, part))


async def parts(db, fid, size):
    for index in range((size + PART_SIZE - 1) // PART_SIZE):
        found = await row(db, "SELECT content FROM chat_file_parts WHERE file_id=? AND part=?", (fid, index))
        if found is None:
            break
        yield found[0]


async def prepare_preview(db, fid, size, directory, gate):
    if not image_preview.available():
        raise image_preview.ImagePreparationError("Install the optional document dependencies to analyze larger images")
    async with gate:
        with temporary_file(directory) as source:
            async for block in parts(db, fid, size):
                await run_in_threadpool(source.write, block)
            await run_in_threadpool(source.seek, 0)
            task = asyncio.create_task(run_in_threadpool(image_preview.prepare, source, IMAGE_CONTEXT))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                # Keep the file and the only decode slot alive until the thread closes the image.
                await asyncio.gather(task, return_exceptions=True)
                raise


async def model_input(db, fid, cid, *, directory=None, gate=None):
    item = await row(db, f"SELECT name,size,{FILE_SIZE} FROM chat_files WHERE id=? AND conversation_id=?", (fid, cid))
    if item is None:
        raise HTTPException(404, "Attachment not found")
    name, stored_size, size = item
    mime = image_mime(name)
    if office_extract.suffix(name) in office_extract.DOCUMENTS:
        state = await row(db, "SELECT partial FROM chat_document_index WHERE file_id=?", (fid,))
        detail = "The original file is stored. The full document is not included in this message. "
        if state is None:
            detail += "With Tools enabled, index the document before searching or reading sections."
        else:
            detail += ("The index is partial. " if state[0] else "Supported text was indexed. ")
            detail += "Use the indexed section tools to inspect it."
        return name, None, detail
    if mime and size > IMAGE_CONTEXT:
        if directory is None or gate is None or stored_size is None:
            raise HTTPException(422, "Use an image up to 1 MiB for model analysis")
        return name, "image/jpeg", await prepare_preview(db, fid, size, directory, gate)
    limit = IMAGE_CONTEXT if mime or size <= IMAGE_CONTEXT else TEXT_CONTEXT
    if stored_size is None:
        data, = await row(db, "SELECT substr(content,1,?) FROM chat_files WHERE id=?", (limit, fid))
    else:
        data = bytearray()
        async for part in parts(db, fid, min(size, limit)):
            data.extend(part[:limit - len(data)])
    if mime:
        return name, mime, data
    clipped = size > limit
    text = codecs.getincrementaldecoder("utf-8")().decode(data, final=not clipped)
    if clipped:
        text += "\n\n[Only the first 64 KiB are included. Use authorized attachment tools to search or read later byte ranges.]"
    return name, None, text
