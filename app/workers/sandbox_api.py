"""Optional authenticated execution service. No Atlas controller state is opened."""
import asyncio
from base64 import b64decode, b64encode
from hmac import compare_digest
import os
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import Field

from app.tools.local_execution import MAX_INPUT, run
from app.tools.registry import NoArguments, ToolFailure


class Execution(NoArguments):
    language: Literal["python","shell"]
    source: str = Field(min_length=1,max_length=2000)
    stdin: str = Field("",max_length=4*((MAX_INPUT+2)//3))


def create():
    token = os.environ.get("ATLAS_REMOTE_SANDBOX_TOKEN","")
    if len(token)<32 or len(token)>256 or not token.isascii() or not token.isprintable() or " " in token:
        raise RuntimeError("Configure a dedicated remote sandbox token of 32 to 256 printable characters.")
    memory = int(os.environ.get("ATLAS_REMOTE_SANDBOX_MEMORY_MIB","128"))
    if not 128<=memory<=512:
        raise RuntimeError("Remote sandbox memory must be 128 to 512 MiB.")
    return worker(token,memory=memory)


def worker(token, *, memory=128):
    executor = FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    slot = asyncio.Lock()

    @executor.post("/execute")
    async def execute(request: Request, authorization: str | None = Header(None)):
        expected = ("Bearer "+token).encode()
        if not authorization or not compare_digest(authorization.encode(),expected):
            raise HTTPException(401,"Invalid remote sandbox credential.")
        buffer = bytearray()
        async for part in request.stream():
            if len(buffer)+len(part)>4*((MAX_INPUT+2)//3)+32*1024:
                raise HTTPException(413,"Sandbox input is too large.")
            buffer.extend(part)
        try:
            data = Execution.model_validate_json(buffer)
            program = data.source.encode("utf-8")
            payload = b64decode(data.stdin,validate=True)
            if len(payload)>MAX_INPUT:
                raise ValueError()
        except ValueError:
            raise HTTPException(422,"Submit bounded reviewed Python or shell source.") from None
        if slot.locked():
            raise HTTPException(409,"The remote sandbox is busy.")

        async def disconnected():
            while not await request.is_disconnected():
                await asyncio.sleep(.05)

        async with slot:
            task = asyncio.create_task(run(program,payload,strict=True,shell=data.language=="shell",memory=memory))
            monitor = asyncio.create_task(disconnected())
            try:
                completed,_ = await asyncio.wait({task,monitor},return_when=asyncio.FIRST_COMPLETED)
                if task not in completed:
                    raise HTTPException(499,"The controller disconnected.")
                return {"stdout":b64encode(task.result()).decode("ascii")}
            except ToolFailure as exc:
                raise HTTPException(422,str(exc)) from None
            finally:
                for pending in (task,monitor):
                    if not pending.done():
                        pending.cancel()
                await asyncio.gather(task,monitor,return_exceptions=True)

    return executor
