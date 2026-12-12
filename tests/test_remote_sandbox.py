import asyncio
from contextlib import contextmanager
import secrets
import socket
import threading
import time
from types import SimpleNamespace

import httpx
from pydantic import SecretStr
import pytest
import uvicorn

from app.tools import remote_execution
from app.tools.registry import ToolFailure
from app.workers import sandbox_api
from test_executables import isolation


@contextmanager
def serve(app):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, ws="none"))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started and time.monotonic() < deadline:
                time.sleep(.02)
            assert server.started
            yield f"http://127.0.0.1:{listener.getsockname()[1]}/execute"
        finally:
            server.should_exit = True
            thread.join(5)
            assert not thread.is_alive()


def test_worker_authentication_output_and_limits(isolation):
    token = secrets.token_urlsafe()
    with serve(sandbox_api.worker(token)) as url:
        assert httpx.post(url, content=b"invalid").status_code == 401
        route = SimpleNamespace(remote_sandbox_url=url, remote_sandbox_token=SecretStr(token))

        async def check():
            assert await remote_execution.run(route,b"print(sum(range(10)))",shell=False) == b"45\n"
            program = b"import sys; print(len(sys.stdin.buffer.read()))"
            assert await remote_execution.run(route,program,shell=False,payload=b"A"*16384) == b"16384\n"
            assert await remote_execution.run(route,program,shell=False,payload=b"A"*262144) == b"262144\n"
            with pytest.raises(ToolFailure,match="HTTP 422"):
                await remote_execution.run(route,program,shell=False,payload=b"A"*262145)
            assert await remote_execution.run(route,b"printf '%s' approved",shell=True) == b"approved"
            with pytest.raises(ToolFailure,match="HTTP 422"):
                await remote_execution.run(route,b"print('X' * 100_000)",shell=False)
            route.remote_sandbox_token = SecretStr(secrets.token_urlsafe())
            with pytest.raises(ToolFailure,match="dedicated credential"):
                await remote_execution.run(route,b"print(1)",shell=False)

        asyncio.run(check())


def test_worker_releases_slot_after_disconnect(monkeypatch):
    token = secrets.token_urlsafe()
    running = threading.Event()
    stopped = threading.Event()

    async def execute(program, payload, **settings):
        if program == b"wait":
            running.set()
            try:
                await asyncio.sleep(30)
            finally:
                stopped.set()
        return b"ready"

    monkeypatch.setattr(sandbox_api,"run",execute)
    with serve(sandbox_api.worker(token)) as url:
        route = SimpleNamespace(remote_sandbox_url=url, remote_sandbox_token=SecretStr(token))

        async def check():
            task = asyncio.create_task(remote_execution.run(route,b"wait",shell=False))
            assert await asyncio.to_thread(running.wait,3)
            with pytest.raises(ToolFailure,match="busy"):
                await remote_execution.run(route,b"ready",shell=False)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await asyncio.to_thread(stopped.wait,3)
            assert await remote_execution.run(route,b"ready",shell=False) == b"ready"

        asyncio.run(check())
