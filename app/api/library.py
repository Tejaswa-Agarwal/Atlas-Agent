"""Transactional snapshots of generated files in their originating scope."""
import json
import time
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import Field

from app.api.team import Actor, Approval
from app.core import agents, attachments
from app.core.team import digest, row
from app.tools import library_zip

routes = APIRouter(prefix="/v1", tags=["Saved files"])
WRITERS = ("owner", "admin", "member")


@routes.post("/runs/{rid}/artifacts/{aid}/{action}")
async def snapshot(rid: str, aid: str, action: Literal["save","revise"], data: Approval,
                   actor: Actor, request: Request):
    state = request.app.state
    async with state.team.change(actor, "artifact_"+action, aid, WRITERS) as db:
        source = await row(db, """SELECT a.name,coalesce(a.size,length(a.content)),a.size,
            r.conversation_id,r.project_id FROM chat_artifacts a JOIN chat_runs r ON r.id=a.run_id
            WHERE a.id=? AND r.id=? AND r.status='completed' AND
            ((r.project_id IS NULL AND r.author=?) OR EXISTS
            (SELECT 1 FROM project_members WHERE project_id=r.project_id AND user_id=?))""",
            (aid,rid,actor.id,actor.id))
        if not source:
            raise HTTPException(404,"Generated file unavailable")
        name,size,chunked,cid,pid = source
        await agents.conversation_agent(db,cid,actor.id)
        revision = action == "revise"
        if revision and not await row(db,"SELECT 1 FROM conversations WHERE id=? AND archived=0",(cid,)):
            raise HTTPException(409,"Revisions require an active named conversation")
        table,parts = ("chat_files","chat_file_parts") if revision else ("library_files","library_parts")
        existing = await row(db,f"SELECT id FROM {table} WHERE source_artifact=?",(aid,))
        if existing:
            return {"id":existing[0],"name":name,"size":size}
        if size > state.settings.attachment_limit_bytes:
            raise HTTPException(413,"File exceeds the configured attachment limit")
        await attachments.check_storage(db,state.settings,size)
        fid = uuid4().hex
        if revision:
            count, = await row(db,"SELECT count(*) FROM chat_files WHERE conversation_id=?",(cid,))
            if count >= 16:
                raise HTTPException(409,"Conversation attachment limit reached")
            await db.execute("""INSERT INTO chat_files(id,conversation_id,author,name,content,size,source_artifact)
                VALUES(?,?,?,?,X'',?,?)""",(fid,cid,actor.id,name,size,aid))
        else:
            await db.execute("""INSERT INTO library_files(id,author,project_id,name,size,source_artifact)
                VALUES(?,?,?,?,?,?)""",(fid,actor.id,pid,name,size,aid))
        if chunked is None:
            await db.execute(f"INSERT INTO {parts} SELECT ?,0,content FROM chat_artifacts WHERE id=?",(fid,aid))
        else:
            await db.execute(f"INSERT INTO {parts} SELECT ?,part,content FROM chat_artifact_parts WHERE artifact_id=?",
                             (fid,aid))
        copied, = await row(db,f"SELECT coalesce(sum(length(content)),0) FROM {parts} WHERE file_id=?",(fid,))
        if copied != size:
            raise HTTPException(409,"Source file is incomplete")
    return {"id":fid,"name":name,"size":size}


VISIBLE = """((project_id IS NULL AND author=?) OR EXISTS
    (SELECT 1 FROM project_members m WHERE m.project_id=library_files.project_id AND m.user_id=?))"""


@routes.post("/library", status_code=201)
async def upload(request: Request, actor: Actor, name: str = Query(min_length=1,max_length=100),
                 project_id: str | None = None, folder_id: str | None = None):
    state = request.app.state
    actor.require(*WRITERS)
    await state.team.access(actor.id,project_id)
    document = attachments.upload_format(name)
    limit = state.settings.attachment_limit_bytes
    if request.headers.get("content-length","").isdigit() and int(request.headers["content-length"])>limit:
        raise HTTPException(413,"File exceeds the configured attachment limit")
    fid = uuid4().hex
    with attachments.temporary_file(state.team.path.parent) as file:
        size = await attachments.stage(request,file,attachments.image_mime(name),document=document,maximum=limit)
        async with state.team.change(actor,"library_upload",fid,WRITERS) as db:
            await state.team.access(actor.id,project_id,db=db)
            await require_folder(db,actor,project_id,folder_id)
            await attachments.check_storage(db,state.settings,size)
            await db.execute("INSERT INTO library_files(id,author,project_id,name,size,folder_id) VALUES(?,?,?,?,?,?)",
                             (fid,actor.id,project_id,name,size,folder_id))
            await attachments.store_parts(db,fid,file,size,library=True)
    return {"id":fid,"name":name,"size":size}


@routes.get("/library")
async def listing(request: Request, response: Response, actor: Actor, project_id: str | None = None,
                  q: str = Query("",max_length=100), offset: int = Query(0,ge=0,le=2147483647),
                  folder_id: str | None = None, sort: Literal["recent","size","name"]="recent"):
    order = {"recent":"created_at DESC","size":"size DESC","name":"name COLLATE NOCASE"}[sort]
    team = request.app.state.team
    await team.access(actor.id,project_id)
    if folder_id:
        await require_folder(team.db,actor,project_id,folder_id)
    response.headers["Cache-Control"]="no-store"
    async with team.db.execute(f"""SELECT id,name,size,created_at,folder_id,coalesce(modified_at,created_at) FROM library_files
        WHERE project_id IS ? AND {VISIBLE} AND (? IS NULL OR coalesce(folder_id,'')=?) AND instr(lower(name),lower(?))>0
        ORDER BY {order},id LIMIT 51 OFFSET ?""",(project_id,actor.id,actor.id,folder_id,folder_id,q,offset)) as cursor:
        return [dict(id=fid,name=name,size=size,created_at=stamp,folder_id=folder,modified_at=modified)
                async for fid,name,size,stamp,folder,modified in cursor]


@routes.get("/library/{fid}")
async def download(fid: str, request: Request, actor: Actor):
    team = request.app.state.team
    item = await row(team.db,f"SELECT name,size,project_id FROM library_files WHERE id=? AND {VISIBLE}",
                     (fid,actor.id,actor.id))
    if not item:
        raise HTTPException(404,"Saved file unavailable")
    name,size,pid = item

    async def stream():
        for part in range((size+attachments.PART_SIZE-1)//attachments.PART_SIZE):
            await team.access(actor.id,pid)
            block = await row(team.db,"SELECT content FROM library_parts WHERE file_id=? AND part=?",(fid,part))
            if block is None:
                return
            yield block[0]

    return StreamingResponse(stream(),media_type="application/octet-stream",
        headers={"Cache-Control":"no-store","Content-Length":str(size),"X-Content-Type-Options":"nosniff",
                 "Content-Disposition":"attachment; filename*=UTF-8''"+quote(name,safe="")})


@routes.delete("/library/{fid}")
async def remove(fid: str, data: Approval, actor: Actor, request: Request):
    async with request.app.state.team.change(actor,"library_delete",fid,WRITERS) as db:
        deleted = await db.execute(f"DELETE FROM library_files WHERE id=? AND {VISIBLE}",(fid,actor.id,actor.id))
        if not deleted.rowcount:
            raise HTTPException(404,"Saved file unavailable")
    return {"deleted":True}

class Rename(Approval):
    original: str = Field(min_length=1,max_length=100)
    name: str = Field(min_length=1,max_length=100)


@routes.put("/library/{fid}")
async def rename(fid: str, data: Rename, actor: Actor, request: Request):
    attachments.upload_format(data.name)
    if data.original.rsplit(".",1)[-1].lower()!=data.name.rsplit(".",1)[-1].lower():
        raise HTTPException(422,"Keep the original file extension")
    async with request.app.state.team.change(actor,"library_rename",fid,WRITERS) as db:
        updated = await db.execute(f"UPDATE library_files SET name=?,modified_at=CAST(strftime('%s','now') AS INTEGER) WHERE id=? AND name=? AND {VISIBLE}",
                                   (data.name,fid,data.original,actor.id,actor.id))
        if not updated.rowcount:
            raise HTTPException(409,"File unavailable or renamed. Refresh Files.")
    return {"updated":True}


class Folder(Approval):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[\w -]+$")


async def require_folder(db, actor, project, folder):
    if folder is None:
        return
    if not await row(db, """SELECT 1 FROM library_folders WHERE id=? AND project_id IS ?
        AND (project_id IS NOT NULL OR author=?)""",(folder,project,actor.id)):
        raise HTTPException(404,"Folder unavailable")


@routes.get("/library-folders")
async def folders(request: Request, response: Response, actor: Actor, project_id: str | None = None):
    team = request.app.state.team
    await team.access(actor.id,project_id)
    response.headers["Cache-Control"]="no-store"
    async with team.db.execute("""SELECT id,name FROM library_folders WHERE project_id IS ?
        AND ((project_id IS NULL AND author=?) OR EXISTS (SELECT 1 FROM project_members m
        WHERE m.project_id=library_folders.project_id AND m.user_id=?)) ORDER BY name""",
        (project_id,actor.id,actor.id)) as cursor:
        return [{"id":fid,"name":name} async for fid,name in cursor]


@routes.post("/library-folders",status_code=201)
async def create_folder(data: Folder, request: Request, actor: Actor, project_id: str | None = None):
    team = request.app.state.team
    folder = uuid4().hex
    async with team.change(actor,"library_create_folder",folder,WRITERS) as db:
        await team.access(actor.id,project_id,db=db)
        count, = await row(db,"""SELECT count(*) FROM library_folders WHERE project_id IS ?
            AND (project_id IS NOT NULL OR author=?)""",(project_id,actor.id))
        if count>=200:
            raise HTTPException(409,"This library already has 200 folders")
        await db.execute("INSERT INTO library_folders VALUES(?,?,?,?)",(folder,actor.id,project_id,data.name))
    return {"id":folder,"name":data.name}


@routes.delete("/library-folders/{folder}")
async def delete_folder(folder: str, data: Approval, request: Request, actor: Actor, project_id: str | None = None):
    team = request.app.state.team
    async with team.change(actor,"library_delete_folder",folder,WRITERS) as db:
        await team.access(actor.id,project_id,db=db)
        await require_folder(db,actor,project_id,folder)
        if await row(db,"SELECT 1 FROM library_files WHERE folder_id=?",(folder,)):
            raise HTTPException(409,"Move or remove the files before deleting this folder")
        await db.execute("DELETE FROM library_folders WHERE id=?",(folder,))
    return {"deleted":True}


class Batch(Approval):
    request_id: str = Field(pattern=r"^[0-9a-f-]{32,36}$")
    action: Literal["move","copy","delete","zip","extract","pdf","edit","convert","slide","illustrate","resize"]
    edge: int = Field(default=1600,ge=32,le=3200)
    slide: int = Field(default=1,ge=1,le=100)
    target: str = Field(default="",max_length=256)
    value: str = Field(default="",max_length=2000)
    sheet: str = Field(default="",max_length=64)
    pages: list[str] | None = Field(default=None,max_length=10)
    name: str | None = Field(default=None,max_length=100)
    files: list[str] = Field(min_length=1,max_length=50)
    destination: str | None = Field(default=None,max_length=32)


@routes.post("/library-batch")
async def batch(data: Batch, request: Request, actor: Actor, project_id: str | None = None):
    state = request.app.state
    if data.action in ("pdf","edit","convert","slide","illustrate","resize"):
        raise HTTPException(422,"Use library jobs for document processing")
    if len(set(data.files))!=len(data.files) or any(len(fid)>64 for fid in data.files):
        raise HTTPException(422,"Select distinct files")
    fingerprint = signature(project_id,data)
    async with state.team.change(actor,"library_"+data.action,data.request_id,WRITERS) as db:
        await state.team.access(actor.id,project_id,db=db)
        previous = await row(db,"SELECT fingerprint FROM library_operations WHERE actor=? AND request_id=?",
                             (actor.id,data.request_id))
        if previous:
            if previous[0]!=fingerprint:
                raise HTTPException(409,"This request identifier has already been used")
            return {"processed":len(data.files)}
        sources = await selected_sources(db,state,actor,project_id,data)
        if data.action=="zip":
            await library_zip.pack(db,state,actor,project_id,data.destination,sources,data.name)
        elif data.action=="extract":
            await library_zip.unpack(db,state,actor,project_id,data.destination,sources)
        else:
            await apply_files(db,actor,project_id,data,sources)
        await db.execute("INSERT INTO library_operations VALUES(?,?,?)",(actor.id,data.request_id,fingerprint))
    return {"processed":len(sources)}


async def apply_files(db,actor,project_id,data,sources):
    for fid,name,size in sources:
        if data.action=="move":
            await db.execute("""UPDATE library_files SET folder_id=?,modified_at=CAST(strftime('%s','now') AS INTEGER)
                WHERE id=?""",(data.destination,fid))
        elif data.action=="delete":
            await db.execute("DELETE FROM library_files WHERE id=?",(fid,))
        else:
            target = uuid4().hex
            await db.execute("""INSERT INTO library_files(id,author,project_id,name,size,folder_id)
                VALUES(?,?,?,?,?,?)""",(target,actor.id,project_id,name,size,data.destination))
            await db.execute("INSERT INTO library_parts SELECT ?,part,content FROM library_parts WHERE file_id=?",
                             (target,fid))
            copied, = await row(db,"SELECT coalesce(sum(length(content)),0) FROM library_parts WHERE file_id=?",(target,))
            if copied!=size:
                raise HTTPException(409,"Incomplete source file")


def signature(project_id,data):
    key = (project_id,data.action,data.files,data.destination,data.name)
    if data.action=="resize":
        return digest(repr((*key,data.edge)))
    if data.action=="slide":
        return digest(repr((*key,data.slide)))
    if data.action=="edit":
        return digest(repr((*key,data.target,data.value,data.sheet)))
    return digest(repr((*key,data.pages) if data.action=="pdf" else key))


async def selected_sources(db,state,actor,project_id,data):
    await require_folder(db,actor,project_id,data.destination)
    placeholders = ",".join("?" for _ in data.files)
    async with db.execute(f"""SELECT id,name,size FROM library_files WHERE project_id IS ?
        AND {VISIBLE} AND id IN ({placeholders})""",(project_id,actor.id,actor.id,*data.files)) as cursor:
        sources = await cursor.fetchall()
    if len(sources)!=len(data.files):
        raise HTTPException(404,"Selection unavailable. Refresh Files.")
    if data.action=="copy":
        total = sum(size for _,_,size in sources)
        if total>state.settings.attachment_limit_bytes:
            raise HTTPException(413,"Copy fewer files in one request")
        await attachments.check_storage(db,state.settings,total)
    return sources


@routes.post("/library-jobs",status_code=202)
async def enqueue_library(data: Batch, request: Request, actor: Actor, project_id: str | None = None):
    state = request.app.state
    if any(len(fid)>64 for fid in data.files) or any(len(value)>400 for value in data.pages or []):
        raise HTTPException(422,"Selection too long")
    if data.action not in ("copy","zip","extract","pdf","edit","convert","slide","illustrate","resize") or len(set(data.files))!=len(data.files):
        raise HTTPException(422,"Select distinct files to copy, package or extract")
    jid = digest("library:"+actor.id+":"+data.request_id)[:32]
    fingerprint = signature(project_id,data)
    async with state.team.change(actor,"library_queue",jid,WRITERS) as db:
        await state.team.access(actor.id,project_id,db=db)
        existing = await row(db,"SELECT spec FROM jobs WHERE id=? AND owner_id=?",(jid,actor.id))
        if existing:
            if json.loads(existing[0]).get("fingerprint")!=fingerprint:
                raise HTTPException(409,"Request ID already used")
            return {"id":jid}
        if await row(db,"SELECT 1 FROM library_operations WHERE actor=? AND request_id=?",(actor.id,data.request_id)):
            raise HTTPException(409,"Request already completed")
        sources = await selected_sources(db,state,actor,project_id,data)
        spec = json.dumps({"library_batch":data.model_dump(),"fingerprint":fingerprint,
                           "sources":sorted(sources),"kind":"agent","prompt":"Library "+data.action})
        await db.execute("""INSERT INTO jobs(id,owner_id,project_id,kind,spec,run_at,progress)
            VALUES(?,?,?,'agent',?,?,?)""",(jid,actor.id,project_id,spec,int(time.time()),"Queued library "+data.action))
    return {"id":jid}


@routes.get("/library/{fid}/preview")
async def preview_file(fid: str, request: Request, response: Response, actor: Actor):
    from app.core.document_preview import preview
    result = await preview(request.app.state,response,await download(fid,request,actor))
    await download(fid,request,actor)
    return result


@routes.get("/library-jobs")
async def active_library(request: Request, response: Response, actor: Actor, project_id: str | None = None):
    response.headers["Cache-Control"]="no-store"
    state = request.app.state
    await state.team.access(actor.id,project_id)
    entry = await row(state.db,"""SELECT id FROM jobs WHERE owner_id=? AND project_id IS ?
        AND status IN ('queued','running') AND json_type(spec,'$.library_batch')='object'
        ORDER BY rowid LIMIT 1""",(actor.id,project_id))
    return {"id":entry[0] if entry else None}


@routes.post("/library-jobs/{jid}/retry",status_code=202)
async def retry_library(jid: str, data: Approval, request: Request, actor: Actor):
    state = request.app.state
    async with state.team.change(actor,"library_retry",jid,WRITERS) as db:
        entry = await row(db,"""SELECT project_id,spec,status,attempts FROM jobs
            WHERE id=? AND owner_id=? AND json_type(spec,'$.library_batch')='object'""",(jid,actor.id))
        if not entry:
            raise HTTPException(404,"File task unavailable")
        pid,source,status,attempts = entry
        await state.team.access(actor.id,pid,db=db)
        spec = json.loads(source)
        batch_data = Batch.model_validate(spec["library_batch"])
        if status not in ("failed","cancelled") or attempts>=3:
            raise HTTPException(409,"Task is active, complete or out of retries")
        if await row(db,"SELECT 1 FROM library_operations WHERE actor=? AND request_id=?",
                     (actor.id,batch_data.request_id)):
            raise HTTPException(409,"Task already published")
        records = await selected_sources(db,state,actor,pid,batch_data)
        if sorted(map(list,records))!=spec["sources"]:
            raise HTTPException(409,"Source files changed. Start a new task.")
        await db.execute("""UPDATE jobs SET status='queued',progress='Retrying file task',lease=NULL,
            lease_until=NULL,finished_at=NULL,deadline=NULL,error=NULL,run_at=? WHERE id=?""",(int(time.time()),jid))
    return {"id":jid}


class RenameFolder(Folder):
    original: str = Field(min_length=1,max_length=80)


@routes.put("/library-folders/{folder}")
async def rename_folder(folder: str, data: RenameFolder, request: Request, actor: Actor, project_id: str | None = None):
    team = request.app.state.team
    async with team.change(actor,"library_rename_folder",folder,WRITERS) as db:
        await team.access(actor.id,project_id,db=db)
        await require_folder(db,actor,project_id,folder)
        changed = await db.execute("UPDATE library_folders SET name=? WHERE id=? AND name=? COLLATE BINARY",
                                   (data.name,folder,data.original))
        if not changed.rowcount:
            raise HTTPException(409,"Folder name changed. Refresh Files before renaming.")
    return {"id":folder,"name":data.name}
