# Atlas handoff for Codex Cloud

Start from `main` in the existing [private Atlas Agent repository](https://github.com/Tejaswa-Agarwal/Atlas-Agent). The workspace baseline is v0.8.1, SQLite schema 8. Read [AGENTS.md](AGENTS.md), [PROJECT_STATUS.md](PROJECT_STATUS.md), [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP.md](ROADMAP.md) and the [README](README.md). The local app and its database belong to the developer's machine. A Cloud checkout starts with source and needs its own disposable installation for tests.

## Decisions carried forward

- Atlas is a lightweight self-hosted multi-user team agent. The user shifted the original backend-first plan to a browser-first control panel. The owner claims a fresh installation, configures providers and invites members, who can chat from the browser. Routine administration should work without SSH or manual configuration edits. An installer delivers a private setup code once.
- Preserve private conversations/memory, shared project and team knowledge, role enforcement, human-reviewed writes, versioned APIs, existing data and authenticated workers. Discord and Telegram are optional clients. Discord exists and Telegram is pending.
- Use only free models with the supplied NVIDIA and OpenRouter keys. The implementation pins official endpoints and the approved NVIDIA NIM model. OpenRouter uses `openrouter/free` by default and accepts validated `:free` model IDs through browser settings. Recheck free eligibility before changing a live provider configuration. Never route those keys to a different endpoint or fall back to paid inference.
- Keep a single low-memory controller on Ubuntu, with SQLite WAL, server-enforced scoped access and isolated workers for expensive tasks. The current responsive console is static JavaScript served by FastAPI. React, TypeScript, Vite and Tailwind are preferred for the expanded UI. Deliver real controls together with their backend effects and retain existing routes during migration.

## Earlier failures and what worked

- Initial isolated live tests returned HTTP 503. NVIDIA logged `protocol` and OpenRouter logged `credentials`. Unsetting a shell-exported Atlas bearer allowed the saved controller token to take precedence and did not resolve upstream provider errors. Diagnose each route independently and use sanitized categories without logging upstream credentials or request bodies.
- The current free routes subsequently passed independently in the v0.8.0 live suite. The early browser connection probe capped output at 32 tokens, which could leave a reasoning model without visible text and produce `protocol`. The probe now uses the effective route token limit, normally 1,024. Provider responses and rate limits remain service-dependent.
- A transient Chrome startup check reported connection refused. Restarting the disposable test controller and waiting for its health endpoint resolved it. Desktop and mobile v0.8.1 lifecycle checks later passed in Chrome with a real free NVIDIA reply. The 62-pass offline result and live verification scope are recorded in the status document. Temporary scripts, logs and credentials from the desktop session are machine-local.

## Start in Cloud

From the repository root, with Python 3.12 or newer available:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
node --check app/dashboard/console.js
```

For a clean browser instance, run the following in a terminal from the repository root and open `/dashboard/` through the environment's preview. Use HTTPS when the browser address is outside loopback.

```sh
atlas_smoke_dir="$(mktemp -d)"
ATLAS_DB_PATH="$atlas_smoke_dir/atlas.sqlite3" ATLAS_API_TOKEN= NVIDIA_API_KEY= OPENROUTER_API_KEY= DISCORD_BOT_TOKEN= \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 32
```

The one-time claim file is adjacent to the database. Use it privately. Browser setup can be exercised without inference credentials. Use the existing pytest fixtures and HTTPX mock transport for deterministic inference. With explicit opt-in and separately provisioned free credentials, run `ATLAS_LIVE_TESTS=1 .venv/bin/python -m pytest -q tests/test_live.py`. Keep all service and provider secrets in local files or Cloud secret storage and out of the prompt, shell transcript and Git.

## Resume milestone 2

1. Reproduce the offline suite and inspect `app/api/team.py`, `app/core/team.py`, `app/api/conversations.py`, `app/providers/compatible.py`, `app/providers/router.py`, `app/core/executor.py` and migrations 002, 005 and 008. Preserve the default private and project transcript where `conversation_id` is null and the existing completed-response endpoints. Named threads already support create, search by title, paginated history, rename, archive/restore and confirmed deletion.
2. Design the next vertical slice around a persisted run, attempts and ordered events. Add the next numbered migration and verify an upgrade from schema 8. Add an authenticated subscription and reconnect cursor, a real provider-stream adapter and a server-side stop path. Keep stream buffers and persisted event retention bounded. Persist terminal state across restarts and identify each fallback attempt when partial output has already reached a user.
3. Wire streaming, reconnect and Stop into the real browser conversation UI once the corresponding endpoints work. Check project membership on subscription and before emitting private results, including after revocation. Keep tool handling and approved writes on their existing permission and replay paths.
4. Verify with two project members, denied or revoked accounts, simulated disconnect/reconnect, cancellation, restart and fallback after partial output. Use mock transports and temporary databases first, then check desktop/mobile browser paths and optional free inference. Record measured results in `PROJECT_STATUS.md`. Continue with edit/resend and regenerate, then the remaining milestone 2 capabilities in `ROADMAP.md`.

The local app is usually served at `http://127.0.0.1:8000/dashboard/`. A v0.7-era installation uses its existing bearer via the **Bearer token** login option. For backups of installations with browser-managed credentials, retain the matching owner-readable encryption key next to the SQLite backup and protect it separately from Git.
