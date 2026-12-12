"""Private account downloads and bounded avatar storage."""
from io import BytesIO
from tempfile import TemporaryFile

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.api.account import ALL_ROLES, keep_password, verify_password
from app.api.team import Approval
from pydantic import Field, SecretStr
from app.core import account_factor
from app.core.account_data import delete_private, erase_pending, export_archive, stop_runs
from app.core.team import row
from app.core.web_identity import COOKIE, cookie_user, limit_login_attempts, require_current_session

routes=APIRouter(prefix="/v1/account",tags=["Personal data"])
AVATAR_LIMIT=2*1024*1024


def image_bytes(content):
    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(content),formats=["PNG","JPEG","WEBP"]) as source:
            if source.width*source.height>4096*4096 or source.is_animated:
                raise ValueError()
            source.thumbnail((256,256))
            pixels=ImageOps.exif_transpose(source).convert("RGB")
            clean=Image.new("RGB",pixels.size)
            clean.paste(pixels)
            result=BytesIO()
            clean.save(result,format="PNG")
            return result.getvalue()
    except (OSError,Image.DecompressionBombError,ValueError):
        raise HTTPException(422,"Use a static PNG, JPEG or WebP profile image.") from None


@routes.put("/avatar")
async def upload_avatar(request:Request):
    user=await cookie_user(request)
    state=request.app.state
    if state.avatar_slot.locked():
        raise HTTPException(429,"Profile image processing is busy.")
    async with state.avatar_slot:
        body=bytearray()
        async for part in request.stream():
            if len(body)+len(part)>AVATAR_LIMIT:
                raise HTTPException(413,"Profile images must be at most 2 MiB.")
            body.extend(part)
        try:
            image=await run_in_threadpool(image_bytes,body)
        except ImportError:
            raise HTTPException(503,"Install the optional document image libraries to enable avatars.") from None
        async with state.team.change(user,"account_avatar_saved",user.id,ALL_ROLES) as db:
            await require_current_session(db,request,user.id)
            await db.execute("INSERT OR REPLACE INTO account_avatars VALUES(?,?)",(user.id,image))
    return {"saved":True}


@routes.get("/avatar")
async def avatar(request:Request):
    user=await cookie_user(request)
    value=await row(request.app.state.db,"SELECT image FROM account_avatars WHERE user_id=?",(user.id,))
    if not value:
        raise HTTPException(404,"No profile picture")
    return Response(value[0],media_type="image/png",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})


@routes.delete("/avatar")
async def remove_avatar(data:Approval,request:Request):
    user=await cookie_user(request)
    async with request.app.state.team.change(user,"account_avatar_removed",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        await db.execute("DELETE FROM account_avatars WHERE user_id=?",(user.id,))
    return {"removed":True}


@routes.get("/export")
async def download_export(request:Request):
    user=await cookie_user(request)
    state=request.app.state
    if state.export_slot.locked():
        raise HTTPException(429,"An account export is already in progress.")
    await state.export_slot.acquire()
    file=None
    async def authorize():
        await require_current_session(state.db,request,user.id)

    async def release():
        if not file.closed:
            file.close()
            state.export_slot.release()

    async def stream():
        try:
            while True:
                await authorize()
                chunk=await run_in_threadpool(file.read,65536)
                if not chunk:
                    break
                yield chunk
        finally:
            await release()

    try:
        file=TemporaryFile(dir=state.settings.database.parent)
        await export_archive(state.db,state.settings.database,user.id,file,authorize)
        await authorize()
        file.seek(0)
    except BaseException:
        if file:
            await release()
        else:
            state.export_slot.release()
        raise
    return StreamingResponse(stream(),media_type="application/zip",background=BackgroundTask(release),
                             headers={"Cache-Control":"no-store","Content-Disposition":'attachment; filename="atlas-personal-data.zip"',
                                      "X-Content-Type-Options":"nosniff"})


class DeleteAccount(Approval):
    password: SecretStr = Field(max_length=256)
    factor: SecretStr = Field(default=SecretStr(""),max_length=32)


@routes.delete("")
async def delete_account(data:DeleteAccount,request:Request,response:Response,background:BackgroundTasks):
    user=await cookie_user(request)
    state=request.app.state
    if user.role=="owner":
        raise HTTPException(403,"The installation owner is protected.")
    limit_login_attempts(request,purpose="settings")
    saved=await verify_password(state,user.id,data.password.get_secret_value())
    async with state.team.change(user,"account_deleted",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        await keep_password(db,user.id,saved)
        await account_factor.require(db,state.vault,user.id,data.factor.get_secret_value().strip())
        stopped=await delete_private(db,user.id)
    stop_runs(state,stopped)
    background.add_task(erase_pending,state)
    response.delete_cookie(COOKIE,path="/")
    response.headers["Cache-Control"]="no-store"
    return {"deleted":True}
