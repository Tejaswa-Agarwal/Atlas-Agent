from dataclasses import dataclass, field
from ipaddress import IPv6Address
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
import os

from dotenv import dotenv_values
from pydantic import SecretStr

HTTP_TOOL_METHODS = frozenset({"GET","POST","PUT","PATCH","DELETE"})

TOOL_GRANTS = frozenset({"clock.read", "calendar.calculate", "files.read", "files.create", "files.propose", "mcp.read", "mcp.call", "skills.read", "custom_http.call", "sandbox.run",
                         "github.read", "web.search", "web.fetch", "system.read", "terminal.diagnostic"})

DEFAULTS = {
    "nvidia": ("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-lightning-30b-a3b"),
    "openrouter": ("https://openrouter.ai/api/v1", "openrouter/free"),
}

GEMINI_ROUTE = ("https://generativelanguage.googleapis.com/v1beta", "gemini-2.5-flash-lite")
GROQ_ROUTE = ("https://api.groq.com/openai/v1", "llama-3.1-8b-instant")
AI_HORDE_BASE = "https://aihorde.net/api/v2"
HOSTED_OPT_IN_ROUTES = {"gemini": GEMINI_ROUTE, "groq": GROQ_ROUTE}


def ai_horde_route(model: str) -> tuple[str, str] | None:
    if re.fullmatch(r"[A-Za-z0-9_.:/+-]{1,160}", model):
        return AI_HORDE_BASE, model
    return None


def parse_custom_routes(raw: str) -> dict[str, tuple[str, str]]:
    """Deployment-managed exact endpoint/model pairs approved for free inference."""
    try:
        routes = json.loads(raw)
        if not isinstance(routes, dict) or len(routes) > 3:
            raise ValueError
        approved = {}
        reserved_hosts = {urlsplit(base).hostname for base, _ in (*DEFAULTS.values(), *HOSTED_OPT_IN_ROUTES.values())}
        reserved_hosts.add(urlsplit(AI_HORDE_BASE).hostname)
        for name, entry in routes.items():
            if not re.fullmatch(r"custom-[a-z0-9][a-z0-9-]{0,30}", name) or type(entry) is not dict or set(entry) != {"base_url", "model"}:
                raise ValueError
            base, model = entry["base_url"], entry["model"]
            if not isinstance(base, str) or len(base) > 256 or not re.fullmatch(r"[!-~]+", base):
                raise ValueError
            url = urlsplit(base)
            host = url.hostname
            if host and ":" in host:
                IPv6Address(host)
            elif not host or len(host) > 253 or not all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in host.rstrip(".").split(".")
            ):
                raise ValueError
            # Restrict custom aliases away from bundled hosts and keep a simple, canonical API path.
            if (host.rstrip(".") in reserved_hosts or url.username is not None
                    or url.password is not None or any(char in base for char in "\\?#%")
                    or not re.fullmatch(r"(?:/[A-Za-z0-9_-]+)*/?", url.path)
                    or (url.port is not None and not 1 <= url.port <= 65535)
                    or not (url.scheme == "https" or (url.scheme == "http" and url.hostname in {"127.0.0.1", "::1"}))):
                raise ValueError
            if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,160}", model):
                raise ValueError
            approved[name] = (base.rstrip("/"), model)
        return approved
    except (ValueError, TypeError):
        raise ValueError("Invalid ATLAS_CUSTOM_FREE_ROUTES") from None


def local_ollama_route(base: str, model: str) -> tuple[str, str]:
    try:
        url = urlsplit(base)
        if (url.scheme, url.hostname) not in {("http", "127.0.0.1"), ("http", "::1")}:
            raise ValueError
        if not re.fullmatch(r"http://(?:127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/?", base):
            raise ValueError
        if url.port == 0 or len(model) > 160 or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*(?::[A-Za-z0-9_.-]+)?", model):
            raise ValueError
        if model.endswith((":cloud", "-cloud")):
            raise ValueError
        return base.rstrip("/"), model if ":" in model else model + ":latest"
    except ValueError:
        raise ValueError("Configure Ollama with a literal loopback HTTP URL and a local model tag") from None


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    model: str
    key: SecretStr
    max_tokens: int = 1024
    timeout_seconds: int = 15
    temperature: float | None = None
    top_p: float | None = None
    thinking: str = "provider"
    reasoning_budget: int | None = None
    decision_mode: bool = False
    decision_schema: dict | None = None
    decision_json_object: bool = False


def configured_search_url(env, key):
    endpoint = (env.get(key) or "").strip()
    if not endpoint:
        return None
    try:
        url = urlsplit(endpoint)
        if (not url.hostname or url.username is not None or url.password is not None or url.query or url.fragment
                or url.port == 0
                or (url.scheme != "https" and not (url.scheme == "http" and url.hostname in {"localhost","127.0.0.1","::1"}))):
            raise ValueError()
    except ValueError:
        raise ValueError(f"{key} requires an HTTPS or loopback HTTP search URL without credentials or query parameters") from None
    if not url.path.strip("/"):
        return url._replace(path="/search").geturl()
    if url.path.endswith("/search/"):
        return url._replace(path=url.path.rstrip("/")).geturl()
    return endpoint


@dataclass(frozen=True)
class Settings:
    token: SecretStr
    database: Path
    providers: tuple[ProviderConfig, ...]

    tool_permissions: frozenset[str] = TOOL_GRANTS

    discord_token: SecretStr | None = None

    search_url: str | None = None

    worker_token: SecretStr | None = None
    job_timeout: int = 300
    job_turns: int = 24
    job_calls: int = 32
    custom_free_routes: dict[str, tuple[str, str]] = field(default_factory=dict)
    ollama_route: tuple[str, str] | None = None
    gemini_free_tier: bool = False
    groq_free_plan: bool = False
    artifact_limit_bytes: int = 50_000_000
    artifact_storage_bytes: int = 500_000_000
    attachment_limit_bytes: int = 50_000_000
    attachment_storage_bytes: int = 1_000_000_000
    document_text_limit: int = 1_000_000
    ai_horde_model: str | None = None
    ai_horde_timeout_seconds: int = 90
    mcp_http_endpoints: tuple[str, ...] = ()
    mcp_local_profiles: dict = field(default_factory=dict)
    custom_http_endpoints: tuple[str, ...] = ()
    executable_profiles: dict = field(default_factory=dict)
    git_skill_sources: dict = field(default_factory=dict)
    custom_http_methods: dict[str, list[str]] = field(default_factory=dict)
    python_sandbox: bool = False
    shell_sandbox: bool = False
    mcp_oauth_endpoints: dict[str,str] = field(default_factory=dict)
    mcp_sse_endpoints: dict[str,str] = field(default_factory=dict)
    remote_sandbox_url: str | None = None
    remote_sandbox_token: SecretStr | None = None
    search_fallback_url: str | None = None
    web_fetch_hosts: tuple[str, ...] = ()
    session_hours: int = 12
    remember_days: int = 30
    smtp_hosts: tuple[str, ...] = ("smtp.gmail.com","smtp.zoho.com","smtp.zoho.eu","smtp.zoho.in","smtp.zoho.com.au")

    office_root: str = ""

    @property
    def credential_routes(self) -> dict[str, tuple[str, str]]:
        routes = dict(self.custom_free_routes)
        if self.gemini_free_tier:
            routes["gemini"] = GEMINI_ROUTE
        if self.groq_free_plan:
            routes["groq"] = GROQ_ROUTE
        if (horde := ai_horde_route(self.ai_horde_model or "")):
            routes["aihorde"] = horde
        return routes

    @classmethod
    def load(cls):
        env = {**dotenv_values(".env", interpolate=False), **os.environ}
        token = env.get("ATLAS_API_TOKEN") or ""
        if token and (len(token) < 32 or not all(
            33 <= ord(c) <= 126 for c in token
        )):
            raise ValueError("ATLAS_API_TOKEN requires at least 32 printable non-space ASCII characters")
        order = [s.strip() for s in env.get("ATLAS_PROVIDER_PRIORITY", "nvidia,openrouter").split(",")]
        if len(order) != len(set(order)) or any(name not in DEFAULTS for name in order):
            raise ValueError("Invalid ATLAS_PROVIDER_PRIORITY")
        providers = []
        for name in order:
            prefix = name.upper()
            key = env.get(f"{prefix}_API_KEY")
            if not key:
                continue
            base, model = DEFAULTS[name]
            base = env.get(f"{prefix}_BASE_URL", base).rstrip("/")
            model = env.get(f"{prefix}_MODEL", model).strip()
            free_base, free_model = DEFAULTS[name]
            if base != free_base:
                raise ValueError(f"{prefix}_BASE_URL must use the official free endpoint")
            if model != free_model:
                raise ValueError(f"{prefix}_MODEL must be {free_model} for free-only routing")
            limit = env.get(f"{prefix}_MAX_TOKENS", "1024")
            if not limit or not limit.isascii() or not limit.isdecimal() or int(limit) < 1:
                raise ValueError(f"{prefix}_MAX_TOKENS must be a positive integer")
            providers.append(ProviderConfig(name, base, model, SecretStr(key), int(limit)))
        grants = frozenset(s.strip() for s in env.get(
            "ATLAS_TOOL_PERMISSIONS", ",".join(sorted(TOOL_GRANTS))
        ).split(",") if s.strip())
        if grants - TOOL_GRANTS:
            raise ValueError("Unknown ATLAS_TOOL_PERMISSIONS entry")
        search_url = configured_search_url(env, "ATLAS_SEARCH_URL")
        search_fallback_url = configured_search_url(env, "ATLAS_SEARCH_FALLBACK_URL")
        if search_fallback_url and (not search_url or urlsplit(search_fallback_url)==urlsplit(search_url)):
            raise ValueError("ATLAS_SEARCH_FALLBACK_URL requires a distinct primary search endpoint")
        web_fetch_hosts = tuple(dict.fromkeys(name.strip().lower()
            for name in env.get("ATLAS_WEB_FETCH_HOSTS", "").split(",") if name.strip()))
        if len(web_fetch_hosts) > 32 or any(not re.fullmatch(
            r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
            name,
        ) for name in web_fetch_hosts):
            raise ValueError("ATLAS_WEB_FETCH_HOSTS accepts up to 32 exact HTTPS hostnames")
        smtp_hosts = tuple(dict.fromkeys(host.strip().lower()
            for host in env.get("ATLAS_SMTP_HOSTS",",".join(cls.smtp_hosts)).split(",") if host.strip()))
        if len(smtp_hosts)>16 or any(not re.fullmatch(
            r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",host
        ) for host in smtp_hosts):
            raise ValueError("ATLAS_SMTP_HOSTS requires exact relay hostnames")
        worker = env.get("ATLAS_WORKER_TOKEN") or None
        if worker and (worker == token or len(worker) < 32 or not all(33 <= ord(c) <= 126 for c in worker)):
            raise ValueError("Use a distinct ATLAS_WORKER_TOKEN of at least 32 printable ASCII characters")
        def bound(key, default, maximum):
            raw = env.get(key, str(default))
            if not raw or not raw.isascii() or not raw.isdecimal() or not 1 <= int(raw) <= maximum:
                raise ValueError(f"{key} must be between 1 and {maximum}")
            return int(raw)
        ollama_model = (env.get("ATLAS_OLLAMA_MODEL") or "").strip()
        ollama = local_ollama_route(env.get("ATLAS_OLLAMA_BASE_URL") or "http://127.0.0.1:11434",
                                    ollama_model) if ollama_model else None
        gemini_tier = env.get("ATLAS_GEMINI_FREE_TIER") or "0"
        if gemini_tier not in {"0", "1"}:
            raise ValueError("ATLAS_GEMINI_FREE_TIER must be 0 or 1")
        groq_plan = env.get("ATLAS_GROQ_FREE_PLAN") or "0"
        if groq_plan not in {"0", "1"}:
            raise ValueError("ATLAS_GROQ_FREE_PLAN must be 0 or 1")
        horde_model = env.get("ATLAS_AI_HORDE_MODEL", "").strip()
        if horde_model and not ai_horde_route(horde_model):
            raise ValueError("Invalid ATLAS_AI_HORDE_MODEL")
        mcp_endpoints = json.loads(env.get("ATLAS_MCP_HTTP_ENDPOINTS") or "[]")
        mcp_profiles = json.loads(env.get("ATLAS_MCP_LOCAL_PROFILES") or "{}")
        if not isinstance(mcp_endpoints, list) or any(not isinstance(item, str) for item in mcp_endpoints) or not isinstance(mcp_profiles, dict):
            raise ValueError("Invalid MCP deployment settings")
        custom_endpoints = json.loads(env.get("ATLAS_CUSTOM_HTTP_ENDPOINTS") or "[]")
        if (not isinstance(custom_endpoints, list) or len(custom_endpoints) > 20
                or any(not isinstance(item, str) or len(item) > 480 for item in custom_endpoints)):
            raise ValueError("Invalid ATLAS_CUSTOM_HTTP_ENDPOINTS")
        executable_profiles = json.loads(env.get("ATLAS_EXECUTABLE_PROFILES") or "{}")
        if not isinstance(executable_profiles,dict) or len(executable_profiles)>12:
            raise ValueError("Invalid ATLAS_EXECUTABLE_PROFILES")
        git_skill_sources = json.loads(env.get("ATLAS_GIT_SKILL_SOURCES") or "{}")
        if not isinstance(git_skill_sources,dict) or len(git_skill_sources)>24:
            raise ValueError("Invalid ATLAS_GIT_SKILL_SOURCES")
        custom_http_methods = json.loads(env.get("ATLAS_CUSTOM_HTTP_METHODS") or "{}")
        if not isinstance(custom_http_methods,dict) or len(custom_http_methods)>20 or any(
            len(target)>480 or not isinstance(methods,list) or not 1<=len(methods)<=5
            or any(not isinstance(method,str) or method not in HTTP_TOOL_METHODS for method in methods)
            for target,methods in custom_http_methods.items()
        ):
            raise ValueError("Invalid ATLAS_CUSTOM_HTTP_METHODS")
        oauth_endpoints = json.loads(env.get("ATLAS_MCP_OAUTH_ENDPOINTS") or "{}")
        if (not isinstance(oauth_endpoints,dict) or len(oauth_endpoints)>12
                or any(target not in mcp_endpoints or not isinstance(endpoint,str) or len(endpoint)>480
                       for target,endpoint in oauth_endpoints.items())):
            raise ValueError("Invalid ATLAS_MCP_OAUTH_ENDPOINTS")
        sse_endpoints = json.loads(env.get("ATLAS_MCP_SSE_ENDPOINTS") or "{}")
        if (not isinstance(sse_endpoints,dict) or len(sse_endpoints)>12
                or any(target not in mcp_endpoints or not isinstance(endpoint,str) or len(endpoint)>480
                       for target,endpoint in sse_endpoints.items())):
            raise ValueError("Invalid ATLAS_MCP_SSE_ENDPOINTS")
        sandbox_url = (env.get("ATLAS_REMOTE_SANDBOX_URL") or "").strip()
        sandbox_token = env.get("ATLAS_REMOTE_SANDBOX_TOKEN") or ""
        if (bool(sandbox_url)!=bool(sandbox_token) or sandbox_token and (
            not 32<=len(sandbox_token)<=256 or not sandbox_token.isascii() or not sandbox_token.isprintable()
            or " " in sandbox_token or sandbox_token in {token,worker,env.get("DISCORD_BOT_TOKEN")}
            or any(sandbox_token==provider.key.get_secret_value() for provider in providers)
        )):
            raise ValueError("Configure a pinned remote sandbox URL with a separate 32 to 256 character token.")
        return cls(SecretStr(token), Path(env.get("ATLAS_DB_PATH", "data/atlas.sqlite3")), tuple(providers), grants,
                   SecretStr(env["DISCORD_BOT_TOKEN"]) if env.get("DISCORD_BOT_TOKEN") else None, search_url,
                   SecretStr(worker) if worker else None, bound("ATLAS_JOB_TIMEOUT_SECONDS", 300, 3600),
                   bound("ATLAS_JOB_MAX_TURNS", 24, 32), bound("ATLAS_JOB_MAX_CALLS", 32, 64),
                   parse_custom_routes(env.get("ATLAS_CUSTOM_FREE_ROUTES") or "{}"), ollama, gemini_tier == "1", groq_plan == "1",
                   bound("ATLAS_ARTIFACT_LIMIT_BYTES", 50_000_000, 100_000_000),
                   bound("ATLAS_ARTIFACT_STORAGE_BYTES", 500_000_000, 10_000_000_000),
                   bound("ATLAS_ATTACHMENT_LIMIT_BYTES", 50_000_000, 50_000_000),
                   bound("ATLAS_ATTACHMENT_STORAGE_BYTES", 1_000_000_000, 10_000_000_000),
                   bound("ATLAS_DOCUMENT_TEXT_LIMIT", 1_000_000, 1_000_000), horde_model or None,
                   bound("ATLAS_AI_HORDE_TIMEOUT_SECONDS", 90, 120), tuple(mcp_endpoints), mcp_profiles, tuple(custom_endpoints), executable_profiles, git_skill_sources, custom_http_methods, env.get("ATLAS_PYTHON_SANDBOX") == "1",
                   env.get("ATLAS_SHELL_SANDBOX") == "1", oauth_endpoints, sse_endpoints, sandbox_url or None,
                   SecretStr(sandbox_token) if sandbox_token else None, search_fallback_url, web_fetch_hosts,
                   bound("ATLAS_SESSION_HOURS", 12, 168), bound("ATLAS_REMEMBER_DAYS", 30, 90), smtp_hosts,
                   env.get("ATLAS_OFFICE_ROOT","").strip())
