import asyncio
import os
import re
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field

from app.api.team import Actor, Approval
from app.tools import workspace

routes = APIRouter(prefix="/v1/workspace", tags=["Workspace"])


class Edit(Approval):
    model_config = {"str_strip_whitespace": False}
    content: str = Field(max_length=workspace.MAX_BYTES)
    original: str | None = Field(default=None, max_length=workspace.MAX_BYTES)


class Removal(Approval):
    model_config = {"str_strip_whitespace": False}
    original: str = Field(max_length=workspace.MAX_BYTES)


def apply(team, uid, pid, action, *args):
    with workspace.directory(team.path, uid, pid) as fd:
        return action(fd, *args)


def validate_name(name):
    if not re.fullmatch(workspace.NAME, name):
        raise HTTPException(422, "Use a simple .txt, .md, .csv or .json filename")


@routes.get("")
async def files(request: Request, response: Response, actor: Actor, project_id: str | None = None):
    team = request.app.state.team
    await team.access(actor.id, project_id)
    try:
        names = await asyncio.to_thread(apply, team, actor.id, project_id, workspace.listing)
    except (OSError, ValueError):
        raise HTTPException(409, "Workspace unavailable") from None
    await team.access(actor.id, project_id)
    response.headers["Cache-Control"] = "no-store"
    return names


@routes.get("/{name}")
async def read(name: str, request: Request, response: Response, actor: Actor, project_id: str | None = None, download: bool = False):
    validate_name(name)
    team = request.app.state.team
    await team.access(actor.id, project_id)
    try:
        content = await asyncio.to_thread(apply, team, actor.id, project_id, workspace.read_text, name)
    except (OSError, ValueError):
        raise HTTPException(404, "File unavailable") from None
    await team.access(actor.id, project_id)
    if download:
        return Response(content,media_type="application/octet-stream",
                        headers={"Content-Disposition":f'attachment; filename="{name}"',
                                 "X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})
    response.headers["Cache-Control"] = "no-store"
    return {"name":name,"content":content}


async def mutate(request, actor, pid, name, action, operation, *args):
    validate_name(name)
    team = request.app.state.team
    async with team.change(actor,action,pid or actor.id,("owner","admin","member")) as db:
        if pid and not await membership(db, actor.id, pid):
            raise HTTPException(404,"Project not found")
        task = asyncio.create_task(asyncio.to_thread(apply,team,actor.id,pid,operation,*args))
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise
        except (OSError, ValueError):
            raise HTTPException(409,"The file changed or is unavailable. Reload and try again.") from None


async def membership(db, uid, pid):
    async with db.execute("SELECT 1 FROM project_members WHERE user_id=? AND project_id=?", (uid,pid)) as cur:
        return await cur.fetchone()


@routes.put("/{name}")
async def write(name: str, data: Edit, request: Request, actor: Actor, project_id: str | None = None):
    if len(data.content.encode()) > workspace.MAX_BYTES:
        raise HTTPException(413,"Maximum workspace file size is 16 KiB")
    await mutate(request,actor,project_id,name,"workspace_write",workspace.publish,
                 uuid4().hex,name,data.content,data.original)
    return {"saved":True}


def unlink(fd, name, original):
    if workspace.read_text(fd,name) != original:
        raise ValueError("File changed")
    os.unlink(name,dir_fd=fd)
    os.fsync(fd)


@routes.delete("/{name}")
async def delete(name: str, data: Removal, request: Request, actor: Actor, project_id: str | None = None):
    await mutate(request,actor,project_id,name,"workspace_delete",unlink,name,data.original)
    return {"deleted":True}
