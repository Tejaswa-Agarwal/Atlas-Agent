"""Bounded flat ZIP interchange. Archive names never become filesystem paths."""
from uuid import uuid4
from zipfile import BadZipFile, ZIP_STORED, ZIP_DEFLATED, ZipFile
from zlib import error as DeflateError

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.core import attachments, office_extract


async def transfer(db, fid, size, output):
    written = 0
    async with db.execute("SELECT content FROM library_parts WHERE file_id=? ORDER BY part",(fid,)) as cursor:
        async for block, in cursor:
            written += len(block)
            if written > size:
                raise HTTPException(409,"Source size changed")
            await run_in_threadpool(output.write,block)
    if written != size:
        raise HTTPException(409,"Source is incomplete")


async def save(db, actor, project, folder, name, file, size, settings):
    if size > settings.attachment_limit_bytes:
        raise HTTPException(413,"Archive output exceeds the upload limit")
    fid = uuid4().hex
    await db.execute("""INSERT INTO library_files(id,author,project_id,folder_id,name,size)
        VALUES(?,?,?,?,?,?)""",(fid,actor.id,project,folder,name,size))
    file.seek(0)
    await attachments.store_parts(db,fid,file,size,library=True)


async def pack(db, state, actor, project, folder, sources, name, *, emit=None):
    if not name or not name.lower().endswith(".zip"):
        raise HTTPException(422,"Choose a ZIP filename")
    attachments.upload_format(name)
    if len({item[1].casefold() for item in sources})!=len(sources):
        raise HTTPException(409,"Rename duplicate filenames before archiving")
    if sum(item[2] for item in sources)>office_extract.MAX_EXPANDED:
        raise HTTPException(413,"Archive input exceeds 24 MiB")
    with attachments.temporary_file(state.team.path.parent) as output:
        with ZipFile(output,"w",compression=ZIP_STORED) as archive:
            for fid,filename,size in sources:
                if size>office_extract.MAX_MEMBER or filename.lower().endswith(".zip"):
                    raise HTTPException(422,"Choose non-ZIP files up to 4 MiB each")
                with archive.open(filename,"w") as entry:
                    await transfer(db,fid,size,entry)
        size = output.tell()
        await attachments.check_storage(db,state.settings,size)
        if emit:
            await emit(name,output,size)
        else:
            await save(db,actor,project,folder,name,output,size,state.settings)


async def unpack(db, state, actor, project, folder, sources, *, emit=None):
    if len(sources)!=1 or not sources[0][1].lower().endswith(".zip"):
        raise HTTPException(422,"Select one ZIP file")
    fid,_,size = sources[0]
    if size>state.settings.attachment_limit_bytes:
        raise HTTPException(413,"ZIP exceeds the upload limit")
    with attachments.temporary_file(state.team.path.parent) as source:
        await transfer(db,fid,size,source)
        try:
            office_extract.check_directory(source)
            with ZipFile(source) as archive:
                entries = office_extract.validated_entries(archive)
                if not 1<=len(entries)<=50:
                    raise HTTPException(422,"Choose a ZIP containing 1–50 files")
                await attachments.check_storage(db,state.settings,sum(item.file_size for item in entries.values()))
                for name,info in entries.items():
                    if (len(name)>100 or "/" in name or name.lower().endswith(".zip")
                            or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                        raise HTTPException(422,"Choose a flat ZIP of supported files without nested archives")
                    document = attachments.upload_format(name)
                    with archive.open(info) as member, attachments.temporary_file(state.team.path.parent) as output:
                        async def blocks():
                            while block := await run_in_threadpool(member.read,attachments.PART_SIZE):
                                yield block
                        written = await attachments.stage_blocks(blocks(),output,attachments.image_mime(name),
                            document=document,maximum=min(info.file_size,state.settings.attachment_limit_bytes))
                        if written!=info.file_size:
                            raise ValueError("Incomplete archive member")
                        if emit:
                            await emit(name,output,written)
                        else:
                            await save(db,actor,project,folder,name,output,written,state.settings)
        except (BadZipFile,ValueError,DeflateError,EOFError,NotImplementedError) as exc:
            raise HTTPException(422,"Unsafe, damaged or oversized ZIP archive") from exc
