from contextlib import AsyncExitStack, asynccontextmanager
import sqlite3
import time
import asyncio

import httpx
from fastapi import FastAPI, HTTPException, Request

from app.workers.cognition import Worker as CognitiveWorker
from app.workers.queue import Queue
from app.api.jobs import routes as job_routes, internal as worker_routes
from app.core.web_identity import initialize
from app.api import library, account, account_admin, admin, mail, browser, conversations, registration, privacy, provider_setup, runs, workspace
from app.api import agent_documents, agent_settings, agents, cognition, custom_http, executables, integrations, mcp, redesign, skills
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.api.writes import routes as write_routes
from app.api.chat import routes
from app.api.memory import routes as memory_routes
from app.api.team import routes as team_routes
from app.core.team import Team
from app.core import controller_limits
from app.core.discord_connection import DiscordConnection, configuration as discord_configuration
from app.config import Settings
from app.database.store import open_database
from app.providers.router import Router
from app.providers.catalog import ChatCatalog


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None):
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config = settings or Settings.load()
        async with open_database(config.database) as db, httpx.AsyncClient(
            transport=transport, timeout=15, limits=httpx.Limits(max_connections=16, max_keepalive_connections=4)
        ) as client, AsyncExitStack() as clients:
            app.state.tool_client = client
            if config.custom_free_routes or config.ollama_route:
                app.state.custom_provider_client = client if transport is not None else await clients.enter_async_context(
                    httpx.AsyncClient(timeout=15, trust_env=False,
                                      limits=httpx.Limits(max_connections=16, max_keepalive_connections=4))
                )
            app.state.settings = config
            app.state.db = db
            app.state.router = Router([])
            app.state.chat_catalog = ChatCatalog(app.state)
            app.state.started = time.monotonic()
            app.state.routing_lock = asyncio.Lock()
            app.state.document_processing = asyncio.Lock()
            app.state.account_cleanup_slot = asyncio.Lock()
            app.state.export_slot = asyncio.Lock()
            app.state.avatar_slot = asyncio.Lock()
            app.state.mail_slot = asyncio.Lock()
            app.state.web_fetch_slots = asyncio.Semaphore(2)
            app.state.mcp_slots = asyncio.Semaphore(2)
            app.state.custom_http_slots = asyncio.Semaphore(2)
            app.state.executable_slot = asyncio.Semaphore(1)
            app.state.git_skill_slot = asyncio.Lock()
            await initialize(app.state)
            await admin.load_preferences(app.state)
            app.state.execution = await controller_limits.load(app.state)
            app.state.direct_executions = 0
            app.state.execution_admission = asyncio.Lock()
            app.state.execution_policy_lock = asyncio.Lock()
            app.state.team = Team(db, config.database)
            async with AsyncExitStack() as stack:
                await stack.enter_async_context(runs.running(app.state))
                app.state.discord = DiscordConnection(app.state)
                stack.push_async_callback(app.state.discord.close)
                await app.state.discord.reload(await discord_configuration(app.state))
                app.state.jobs = Queue(app.state)
                await stack.enter_async_context(app.state.jobs.running())
                app.state.cognition = CognitiveWorker(app.state)
                await stack.enter_async_context(app.state.cognition.running())
                yield

    app = FastAPI(title="Project Atlas", version="0.9.3", lifespan=lifespan)
    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        # FastAPI validation errors may otherwise echo submitted tokens or passwords.
        return JSONResponse(status_code=422,content={"detail":[{"loc":e["loc"],"msg":e["msg"],"type":e["type"]} for e in exc.errors()]})

    app.include_router(browser.routes)
    app.include_router(account.routes)
    app.include_router(library.routes)
    app.include_router(account_admin.routes)
    app.include_router(mail.routes)
    app.include_router(registration.routes)
    app.include_router(privacy.routes)
    app.include_router(conversations.routes)
    app.include_router(runs.routes)
    app.include_router(workspace.routes)
    app.include_router(provider_setup.routes)
    app.include_router(agent_settings.routes)
    app.include_router(agent_documents.routes)
    app.include_router(agents.routes)
    app.include_router(cognition.routes)
    app.include_router(integrations.routes)
    app.include_router(mcp.routes)
    app.include_router(custom_http.routes)
    app.include_router(executables.routes)
    app.include_router(skills.routes)
    app.include_router(redesign.routes)
    app.include_router(admin.routes)
    app.include_router(routes)
    app.include_router(team_routes)
    app.include_router(memory_routes)
    app.include_router(write_routes)
    app.include_router(job_routes)
    app.include_router(worker_routes)

    @app.get("/health")
    async def health(request: Request):
        try:
            async with request.app.state.db.execute("SELECT id FROM chat_requests LIMIT 1") as cursor:
                await cursor.fetchone()
        except sqlite3.Error:
            raise HTTPException(503, "Database unavailable") from None
        status = {"status": "ok"}
        discord = request.app.state.discord.snapshot()
        if discord["enabled"]:
            status["discord"] = "ready" if discord["status"] == "ready" else "disconnected"
        return status

    return app


app = create_app()
