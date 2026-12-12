"""Administrative projections intentionally omit prompts, results and credentials."""
from dataclasses import replace
import math
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import Field

from app.api.team import Actor, Approval, Input
from app.core.team import row
from app.config import HOSTED_OPT_IN_ROUTES, ProviderConfig, ai_horde_route
from pydantic import SecretStr
from app.providers.capabilities import allows_sampling
from app.providers.compatible import CompatibleProvider
from app.providers.ollama import OllamaProvider
from app.providers.gemini import GeminiProvider
from app.providers.ai_horde import AIHordeProvider
from app.providers.custom import reserved_custom_keys, unseal_custom_key

async def administrator(actor: Actor, response: Response):
    response.headers["Cache-Control"] = "no-store"
    actor.require("owner","admin")
    return actor


routes = APIRouter(prefix="/v1/admin",tags=["Dashboard"],dependencies=[Depends(administrator)])


async def rows(db, query, args=()):
    async with db.execute(query,args) as cursor:
        names = [col[0] for col in cursor.description]
        return [dict(zip(names, record)) for record in await cursor.fetchall()]


async def apply_sampling(db, config: ProviderConfig) -> ProviderConfig:
    if not allows_sampling(config):
        return config
    saved = await row(db, """SELECT temperature,top_p FROM provider_sampling
        WHERE name=? AND base_url=? AND model=?""", (config.name, config.base_url, config.model))
    return replace(config, temperature=saved[0], top_p=saved[1]) if saved else config


async def load_preferences(state):
    previous_routes = [provider.config for provider in state.router.providers]
    policy = await rows(state.db,"SELECT timeout_seconds,retries,cooldown_seconds FROM routing_policy WHERE id=1")
    if policy:
        state.router.timeout_seconds = policy[0]["timeout_seconds"]
        state.router.retries = policy[0]["retries"]
        state.router.cooldown_seconds = policy[0]["cooldown_seconds"]
    preferences = await rows(state.db,"SELECT * FROM provider_preferences ORDER BY priority")
    available = {p.name:p for p in state.settings.providers if p.name not in {"ollama", "aihorde"} and p.name not in HOSTED_OPT_IN_ROUTES and not p.name.startswith("custom-")}
    credential_routes = state.settings.credential_routes
    saved_providers = await rows(state.db, "SELECT * FROM managed_providers ORDER BY rowid")
    has_horde = any(saved["name"] == "aihorde" and saved["enabled"] for saved in saved_providers)
    reserved_keys = await reserved_custom_keys(state.db, state.vault, state.settings) if credential_routes or has_horde else []
    ollama = state.settings.ollama_route
    ollama_enabled = ollama is not None
    for saved in saved_providers:
        name=saved["name"]
        if name == "ollama":
            if ollama == (saved["base_url"], saved["model"]):
                ollama_enabled = bool(saved["enabled"])
            continue
        if name in HOSTED_OPT_IN_ROUTES or name == "aihorde" or name.startswith("custom-"):
            route = credential_routes.get(name)
            if name == "aihorde" and not state.settings.ai_horde_model:
                route = ai_horde_route(saved["model"])
            if saved["enabled"] and route and route == (saved["base_url"], saved["model"]):
                key = unseal_custom_key(state.vault, name, route, saved["encrypted_key"])
                if key and key not in reserved_keys:
                    available[name] = ProviderConfig(name, *route, key)
            continue
        if not saved["enabled"]:
            available.pop(name,None)
            continue
        previous=available.get(name)
        encrypted=saved["encrypted_key"]
        key=SecretStr(state.vault.decrypt(encrypted).decode()) if encrypted else (previous.key if previous else None)
        if key:
            available[name]=ProviderConfig(name,saved["base_url"],saved["model"],key,previous.max_tokens if previous else 1024)
    if ollama_enabled:
        available["ollama"] = ProviderConfig("ollama", *ollama, SecretStr(""))
    ordered = []
    for pref in preferences:
        config = available.pop(pref["name"], None)
        if config:
            ordered.append(replace(config, max_tokens=pref["max_tokens"]))
    ordered.extend(available.values())
    ordered = [await apply_sampling(state.db, config) for config in ordered]
    state.router.providers = [
        ({"ollama": OllamaProvider, "gemini": GeminiProvider, "aihorde": AIHordeProvider}.get(config.name, CompatibleProvider))(
            replace(config, timeout_seconds=state.settings.ai_horde_timeout_seconds
                    if config.name == "aihorde" else state.router.timeout_seconds),
            state.custom_provider_client if config.name in state.settings.custom_free_routes or config.name == "ollama" else state.tool_client,
        )
        for config in ordered
    ]
    worker = getattr(state, "cognition", None)
    if worker and previous_routes != [provider.config for provider in state.router.providers]:
        await worker.routes_changed()


class ProviderSetting(Input):
    name: str = Field(min_length=1,max_length=64)
    max_tokens: int = Field(gt=0,le=2147483647)


class RoutingPolicy(Input):
    timeout_seconds: int = Field(ge=1,le=120)
    retries: int = Field(ge=0,le=2)
    cooldown_seconds: int = Field(ge=1,le=600)


class Routing(Approval):
    policy: RoutingPolicy | None = None
    providers: list[ProviderSetting] = Field(min_length=1,max_length=8)


@routes.put("/routing")
async def routing(data: Routing, request: Request, actor: Actor):
    state = request.app.state
    names = [p.name for p in data.providers]
    async with state.routing_lock:
        if sorted(names) != sorted(p.name for p in state.router.providers):
            raise HTTPException(422,"Include each enabled provider exactly once")
        async with state.team.change(actor,"configure_routing",",".join(names),("owner","admin")) as db:
            await db.execute("DELETE FROM provider_preferences")
            await db.executemany("INSERT INTO provider_preferences VALUES(?,?,?)",
                                 [(p.name,i,p.max_tokens) for i,p in enumerate(data.providers)])
            if data.policy:
                await db.execute("INSERT OR REPLACE INTO routing_policy VALUES(1,?,?,?)",
                                 (data.policy.timeout_seconds,data.policy.retries,data.policy.cooldown_seconds))
        await load_preferences(state)
    return {"updated":True}


class Sampling(Approval):
    model: str = Field(min_length=1, max_length=160)
    temperature: float | None = Field(ge=0, le=2)
    top_p: float | None = Field(gt=0, le=1)


@routes.put("/provider-sampling/{name}")
async def save_sampling(name: str, data: Sampling, request: Request, actor: Actor):
    state = request.app.state
    async with state.routing_lock:
        config = next((provider.config for provider in state.router.providers if provider.name == name), None)
        if config is None or config.model != data.model:
            raise HTTPException(409, "The provider route changed. Refresh its settings.")
        if not allows_sampling(config):
            raise HTTPException(422, "Sampling controls are unavailable for this route")
        async with state.team.change(actor, "configure_sampling", name, ("owner", "admin")) as db:
            if data.temperature is None and data.top_p is None:
                await db.execute("DELETE FROM provider_sampling WHERE name=?", (name,))
            else:
                await db.execute("""INSERT INTO provider_sampling(name,base_url,model,temperature,top_p)
                    VALUES(?,?,?,?,?)
                    ON CONFLICT(name) DO UPDATE SET base_url=excluded.base_url,model=excluded.model,
                        temperature=excluded.temperature,top_p=excluded.top_p""",
                    (name, config.base_url, config.model, data.temperature, data.top_p))
        await load_preferences(state)
    return {"updated": True}


@routes.get("/provider-limits")
async def provider_limits(request: Request):
    return request.app.state.router.rate_limit_status()


@routes.get("/overview")
async def overview(request: Request):
    state = request.app.state
    db = state.db
    days = await rows(db,"""WITH RECURSIVE days(day) AS
      (SELECT date('now','-6 days') UNION ALL SELECT date(day,'+1 day') FROM days WHERE day<date('now'))
      SELECT day,count(r.id) AS requests,count(CASE WHEN outcome='success' THEN 1 END) AS successful,
          coalesce(sum(duration_ms),0) AS duration_ms FROM days
      LEFT JOIN chat_requests r ON r.created_at>=day AND r.created_at<date(day,'+1 day')
      GROUP BY day ORDER BY day""")
    counts, = await rows(db,"""SELECT (SELECT count(*) FROM users) AS users,
      (SELECT count(*) FROM jobs WHERE status IN ('queued','running','waiting_approval')) AS active_jobs,
      (SELECT count(*) FROM job_schedules WHERE enabled=1) AS schedules""")
    journal, = await rows(db,"PRAGMA journal_mode")
    now = time.monotonic()
    providers = [{"name":p.name,"model":p.model,"max_tokens":p.config.max_tokens,
                  "cooldown_seconds":max(0,math.ceil(state.router.cooldowns.get(p.name,0)-now)),
                  "sampling_supported":allows_sampling(p.config),
                  "temperature":p.config.temperature,"top_p":p.config.top_p}
                 for p in state.router.providers]
    discord = state.discord.snapshot()
    return {"activity":days,**counts,"providers":providers,"db_mode":journal["journal_mode"],
            "routing_policy":{key:getattr(state.router,key) for key in ("timeout_seconds","retries","cooldown_seconds")},
            "version":request.app.version,"uptime_seconds":int(now-state.started),
            "discord":("ready" if discord["status"] == "ready" else "disconnected") if discord["enabled"] else "disabled",
            "worker_access":"configured" if state.settings.worker_token else "disabled"}


Page = Annotated[int, Query(ge=0,le=1000000)]


@routes.get("/users")
async def users(request: Request, offset: Page = 0, q: str = Query("",max_length=100),
                role: Literal["","owner","admin","member","viewer"] = "",
                status: Literal["","active","suspended","deleted"] = ""):
    return await rows(request.app.state.db,"""SELECT u.id,u.name,u.role,u.discord_id,
        u.suspended_at, d.requested_at AS deleted_at, d.completed_at AS cleanup_completed_at, a.user_id IS NOT NULL AS has_password, u.token_hash IS NOT NULL AS has_token
        FROM users u LEFT JOIN web_accounts a ON a.user_id=u.id
        LEFT JOIN account_deletions d ON d.user_id=u.id
        WHERE (?='' OR instr(lower(u.name),lower(?))>0 OR instr(u.id,?)>0 OR instr(lower(a.login),lower(?))>0)
        AND (?='' OR u.role=?)
        AND (?='' OR ?=CASE WHEN d.user_id IS NOT NULL THEN 'deleted' WHEN u.suspended_at IS NOT NULL THEN 'suspended' ELSE 'active' END)
        ORDER BY u.name,u.id LIMIT 50 OFFSET ?""",(q,q,q,q,role,role,status,status,offset))


@routes.get("/projects")
async def projects(request: Request, actor: Actor, offset: Page = 0):
    return await rows(request.app.state.db,"""SELECT id,name,discord_channel FROM projects
        WHERE created_by=? OR ?='owner' ORDER BY name,id LIMIT 50 OFFSET ?""",(actor.id,actor.role,offset))


@routes.get("/projects/{pid}/members")
async def members(pid: str, request: Request, actor: Actor, offset: Page = 0):
    return await rows(request.app.state.db,"""SELECT u.id,u.name,u.role FROM users u JOIN project_members m ON m.user_id=u.id
        JOIN projects p ON p.id=m.project_id WHERE p.id=? AND (p.created_by=? OR ?='owner')
        ORDER BY u.name,u.id LIMIT 50 OFFSET ?""",(pid,actor.id,actor.role,offset))


@routes.get("/jobs")
async def jobs(request: Request, offset: Page = 0):
    return await rows(request.app.state.db,"""SELECT id,kind,status,run_at,finished_at,attempts,turns,calls
        FROM jobs ORDER BY rowid DESC LIMIT 50 OFFSET ?""",(offset,))


@routes.get("/requests")
async def requests(request: Request, offset: Page = 0):
    return await rows(request.app.state.db,"""SELECT id,created_at,outcome,provider,model,duration_ms
        FROM chat_requests ORDER BY created_at DESC,rowid DESC LIMIT 50 OFFSET ?""",(offset,))
