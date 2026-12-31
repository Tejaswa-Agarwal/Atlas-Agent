# Atlas continuity handoff · 2026-12-31

**Start here in a fresh Codex session.** Read [AGENTS.md](AGENTS.md) for engineering rules, [TASKS.md](TASKS.md) for the exact remaining gates and next actions, [PROJECT_STATUS.md](PROJECT_STATUS.md), [ROADMAP.md](ROADMAP.md), [ARCHITECTURE.md](ARCHITECTURE.md), [DOCUMENT_AUDIT.md](DOCUMENT_AUDIT.md), [ACCOUNT_SECURITY_AUDIT.md](ACCOUNT_SECURITY_AUDIT.md), [OPENCLAW_AUDIT.md](OPENCLAW_AUDIT.md), [UI_REVIEW.md](UI_REVIEW.md), [CHANGELOG.md](CHANGELOG.md) and [README.md](README.md) for authoritative detail. The entire prior handoff is retained below, so previous decisions and failure investigations remain available. Historical notes reflect their own checkpoint, not necessarily current behavior.

## Snapshot and branch choice

| Item | Verified repository checkpoint |
|---|---|
| Repository | `Tejaswa-Agarwal/Atlas-Agent`, public, AGPL-3.0-only; preserve attribution and license notices. |
| Public default branch at this handoff | `main` at `fbe6cccba732dcf16b08714fc3065bc8e790a6f0` (2026-12-12 merge PR #2). It was an ancestor, 69 commits behind the active development baseline. It does not contain the latest UI/document qualification. |
| Active development before docs-only handoff | `atlas-clawui` at `76d510a81cea05728c5cb9247e3c99d941514e1b` (2026-12-13; Hybrid index added), tree `4de6116a4565d575f8b161636b5ae1f1229650fd`. |
| This handoff branch | `handoff/2026-12-31` based on that exact active commit, docs-only continuity checkpoint. Main and active development code/history are untouched. |
| Server version/schema | `app/main.py` declares v0.9.3; migrations through 057, SQLite schema 57; experimental, not stable v1.0. |
| Last engineering qualification | 2026-12-13 branch checkpoint `80f55ab9ff49a6476858c0bc57a171b710d1aaa3`, tested through `b3866c1`; Phase 2 ready for owner review. Latest three commits add approved **design handoff only**, not implemented Hybrid UI. |
| Deployment | Unknown at this checkpoint. GitHub source presence and reported disposable test passes do not prove a running VPS was upgraded. No service, live data, or build was changed by this documentation task. GitHub Actions workflow `oss-audit.yml` triggers push to `oss-release-prep` or manual dispatch; no main/atlas-clawui workflow runs listed during this check. |

### Recover the work without relying on previous chat context

```sh
git clone https://github.com/Tejaswa-Agarwal/Atlas-Agent.git
cd Atlas-Agent
git fetch origin --prune
git status --short --branch
git log -1 --oneline origin/main
git log -1 --oneline origin/atlas-clawui
git switch --track origin/handoff/2026-12-31
```

On an existing clone, first inspect dirty changes and existing branches; do not force checkout. If the local handoff branch already exists, use `git switch handoff/2026-12-31` and fetch without overwriting work. Verify ancestry and new commits before selecting a base; use a fresh task branch from the reviewed current development state. If authorized to incorporate this handoff into the active branch, fast-forward it only if the exact expected source remains the ancestor; otherwise make a reviewed docs-only integration without rewriting history. Do not advance main or deploy simply because the docs exist.

## Product and architecture decisions

Atlas is a lightweight self-hosted browser-first multi-user agent, with companion Android client and optional Discord. Intended owner workflow: secure installation claim, provider configuration, create invitations, authorized members sign in and chat; routine operations should be in the UI rather than require SSH. It is independent of OpenClaw's runtime, though comparative UI/feature audit and a ClawUI-derived shell informed the interface. The long-term goal is autonomous-capable assistance, but experimental cognition and independent proactive loops are deliberately frozen pending explicit approval.

- Controller: Python 3.12+, FastAPI/Pydantic/Uvicorn one worker (loopback by default), asynchronous HTTPX, SQLite in WAL mode via aiosqlite, APScheduler. SQLite >=3.35 with JSON/FTS5/WAL; the Python interpreter's linked SQLite matters. Keep the roughly 1 GiB host target and bounded concurrency (32), store large work in controlled files and queue expensive work to isolated optional workers.
- Frontend: React/TypeScript/Tailwind + modular Lit ClawUI shell, Vite static bundle at `app/dashboard/next/`; FastAPI serves it. Browser entry `/dashboard/`, aliases `/dashboard/next/` and legacy redirect retained. Missing production bundle intentionally returns 503. Phone-size views must retain keyboard access, readable conversation and drawer, scrolling, direct attachments and inline approval.
- Services and boundaries: `app/main.py`, `app/config.py`, `app/database/store.py`, `migrations/`, `app/api/`, `app/core/`, `app/providers/`, `app/tools/`, `app/workers/`, `app/memory/`, `app/interfaces/`, `frontend/src/`. See README architecture/runbook and architecture document for specifics.
- Stable client APIs: stateless `POST /v1/chat` accepts authenticated messages array, independent session/conversation/project APIs and bounded run/SSE replay including `/v1/runs/*/stream` for durable execution. Do not alter documented payloads, auth or error semantics casually. Review `/docs` on local disposable app and `app/api/chat.py`, `runs.py`, `conversations.py` before client changes.
- Providers: free-only eligible routes; NVIDIA NIM/OpenRouter plus supported configured route adapters for Gemini, Groq, local Ollama, AI Horde and custom compatible providers subject to policy. No assumed free endpoint, unlimited quota, automatic paid fallback or credential reuse. Each route's secret and policy belong to that route. `app/providers/router.py` and config/owner provider management are evidence; live route/fidelity checks remain opt-in.
- Data: private and shared-project conversation, memory, document and workspace scopes. Identity, current membership, role, agent grants, quotas and approval policy are resolved server-side. Revalidate them before protected action/replay/publication; use durable leases, exact approvals and stable receipt identities. Do not disclose real prompts/artifacts, credentials or private metadata in logs or administrative views. Treat tool results, model text and documents as untrusted. Current database/companion key/workspaces must be protected together; do not advertise blanket encryption of all records.
- Companion Android is a **separate repository/build**, not the Atlas backend. Keep endpoint and authorization compatibility, real server capability discovery and per-user bearer credentials. Coordinate cross-repo changes deliberately (version contracts, positive/negative tests, device-test and server rollout separately); never embed server/provider secrets or imply mobile features shipped from a backend-only commit. No Android repository or handset was modified/verified during this handoff.

## Work already implemented and recorded

Read the detailed checkpoint history below rather than re-implement completed paths.

- Browser setup, expiring invitation admission, authentication, independent bearer access, scoped personal/team/project sessions, conversation history/search, provider configuration, tools and execution limits, model selection, streaming/replay/Stop, edit/regenerate, project files, audit and protected action approval.
- Account schemas 48–55: editable profile and sessions; invitations and optional verified registration/SMTP; password recovery; TOTP with recovery protections; owner actions and private export/resumable deletion; role-based, session-bound two-party transfer and permanent old bootstrap credential retirement. Disposable lifecycle gate passed. Production SMTP, actual account recovery and live upgrade remain open.
- Durable execution and queue: persistent jobs, bounded calls, cancellation, revision-bound approvals, grant revalidation, replay/receipt and publication fences. Schema 35 review/lease foundations; remote authenticated worker; optional reviewed MCP/HTTP/local sandbox/Git/ZIP skills. Ordinary and managed chat use authorized scoped tools. Search fallback SearXNG and approved public webpage fetch have strict host/redirect/timeout/byte and permission policy. Hosted fidelity/load unverified.
- Memory and managed agents: scoped SQLite FTS5 retrieval, opt-in capture/summaries, owner management of roles/settings/identity documents, explicit user × agent scope controls. Existing experimental cognition and managed autonomous state exist; do not conclude autonomous production qualification or restart frozen work by default.
- Schema 56 document lineage and 57 folders/batches: scoped immutable revisions, separate personal/project saves, paging, search/sort, folder rename, atomic move/copy/delete/archive/extract. Existing durable queue stages large bounded work and publishes once in a transaction with receipt/final state. Reconnect/retry/cancellation, stale names, current role/lease and quota checks; review [DOCUMENT_AUDIT.md](DOCUMENT_AUDIT.md) for exact per-format gates.
- Optional document workflows: indexed text, PDF pages, images, XLSX/CSV/TSV, office extraction and editing, multi-source PDF assembly, image conversion/resize, authenticated previews, static markup downloads, generated paginated reports, bounded multiple sandbox downloads; preserve format/provenance, resource limits and source immutability. Not unrestricted office editing: optional renderer limits and known fidelity exclusions apply.
- Phase 2 UI: quiet responsive chat-first shell, direct scoped history/project/file navigation, account settings separated from administration, keyboard search, contextual inline approvals/progress/attachments, mobile drawer and focused section navigation. 42 desktop/phone comparisons in `docs/dashboard/phase-2/README.md`. No schema/dependency changes for the Phase 2 UI. One narrow queue resilience fix `007cb479027689c5eb4692f88942e55ecd33822a`: retry only initial idempotent stale-WAL-snapshot update once after 50 ms. Never wrap claim, publish or delivery in a broad retry.
- Approved Hybrid design packet (latest commits `d1d60d1`, `4788a1c`, `76d510a`): [prompt](designs/hybrid/Atlas-Codex-Prompt.md), [spec](designs/hybrid/Atlas-Hybrid-Spec.md), [frame index](designs/hybrid/Atlas-Hybrid-Index.json). This is a design artifact, not an implementation or fresh permission to start. If requested, use exact current Figma frames in both themes, 1440 × 920 / 390 × 844, measured tokens, real API and access states; newest compact drawer/auth decisions override older mockups. Do not invent inaccessible frames. See TASKS for the gate.

## Last reported verification and known issues

- Latest Phase 2 status: **319 Python tests passed, 2 warnings, 10 live opt-in skipped** (9 provider, 1 cognition). Vite production build passed, main chunk warning ~572.86 kB / 178.36 kB gzip. Chromium: 360/390/430/768/1024/1440/1920 widths; 31-surface check 1360 and 390; chat/account/workspace/approval 1280 and 390. Scope, denial, approval, reconnect, background controls and keyboard checks verified on disposable fixtures.
- Queue/job checks 12 each on SQLite 3.37.2 and 3.53.1. Prior scheduler lock during concurrent browser sweep, reproduced stale WAL snapshot; only the initial permission update has bounded retry. Final sweep had no lock, one teardown cancellation was recorded. Production contention is still unqualified. Reproduce with synthetic WAL readers/writers and staging concurrency rather than dismiss.
- Milestone 4 prior gate `d0e334e`: 317 Python tests passed with 10 live skips, 66 focused SQLite 3.37.2 checks; 19 bounded per-process 512 MiB checks, optional LibreOffice test excluded. Populated schema 56→57 upgrade and restore/re-upgrade retained file bytes/timestamps. Current controller + worker concurrent 1 GB host qualification remains missing.
- LibreOffice Impress needed 768 MiB virtual space; Calc exceeded limit. Preserve bounded ReportLab spreadsheet PDF fallback and explicit optional render limitations. Original files stay intact; do not relax parser/sandbox limits for broad claims. Historical preview issues fixed by same-origin authenticated normalized image responses instead of blocked data URLs. Earlier cancelled status became stale on retry; clear inactive results and enforce exact immutable source snapshots.
- Real hardware phone keyboard/safe areas and full accessibility, hosted provider streaming/vision, external SMTP/Discord and other connector delivery, target host memory/concurrency, production rollout/rollback are not established by local fixtures.
- Existing documentation contains earlier checkpoints with different test totals, a 503 when Cloud preview had no listener or gateway auth, stale fixture names/selection locators and outdated migration reconstruction. Preserve those tests and verify the current path; do not reintroduce obsolete startup wrappers, legacy UI or broad retries.
- No test suite was rerun in this docs-only handoff; results above cite the prior source's checked-in reports, not today's new execution.

## Repeatable development and verification

Use a disposable environment with no existing production database or provider secrets. Follow README dependency details; install the optional sets only for tested surfaces. Example fresh development environment:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
# For the documented full feature suite:
.venv/bin/python -m pip install -r requirements-documents.txt -r requirements-mcp.txt -r requirements-worker.txt
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python -m pytest -q -rs
```

Check Python-linked SQLite with `.venv/bin/python -c 'import sqlite3; print(sqlite3.sqlite_version)'`; actual startup also checks JSON, FTS5 and writable WAL. Current source uses Node 20.19+ / 22.12+ or newer compatible build versions. Keep Playwright/system Chromium ready for internal fixtures:

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python scripts/check_stitch_browser.py --screenshots /tmp/atlas-dashboard
.venv/bin/python scripts/check_surface_browser.py --screenshots /tmp/atlas-surfaces
.venv/bin/python scripts/check_chat_browser.py
.venv/bin/python scripts/check_account_browser.py
.venv/bin/python scripts/check_workspace_browser.py
.venv/bin/python scripts/check_stitch_approvals.py
MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/check_document_capacity.py
```

A fresh local smoke app (new temporary database, blank explicit credentials, not a production clone):

```sh
atlas_smoke_dir="$(mktemp -d)"
ATLAS_DB_PATH="$atlas_smoke_dir/atlas.sqlite3" ATLAS_API_TOKEN= NVIDIA_API_KEY= OPENROUTER_API_KEY= DISCORD_BOT_TOKEN= \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 32
```

From another shell check `curl -fsS http://127.0.0.1:8000/health`. Open `/dashboard/` locally; one-time setup claim next to the temporary DB is private and must not be copied into Git/logs. The browser checks run against disposable controllers and deterministic fixtures. Before running any opt-in live provider checks (which spend quota), request explicit consent and provision valid approved free routes privately; README documents `ATLAS_LIVE_TESTS`. Never enable experimental live cognition just to make the suite green.

## Deployment and recovery (reference only; requires owner authorization)

Use current README and `scripts/deploy.sh`; do not assume any real system is using the packaged layout. Inspect exact running service, working directory, venv, service overrides, state path, proxy and deployed version privately before changes. Fresh managed layout example uses loopback controller port 8000, one Uvicorn worker and managed state under `/var/lib/atlas`; root-only environment `/etc/atlas.env`. The separately configured optional worker has its own service and token. No credentials are present in this reference.

- Build and qualify reviewed exact source with complete static assets and ordered migrations; use `./scripts/deploy.sh check` from intended checkout. Fresh installer example `sudo ./scripts/deploy.sh install` optional `--discord`, `--worker`, `--mcp`; never run against an existing installation as a workaround.
- Existing installer-managed service: `./scripts/deploy.sh check-updates`, inspect intended remote commits, then `git merge --ff-only '@{upstream}'` and `sudo ./scripts/deploy.sh update` **only after authorization and target qualification**. For a custom service, follow README's upgrade runbook; do not install a second service or move state.
- Stop services before consistent backup if required by runbook; preserve exact DB, WAL/sidecars, companion installation encryption key, workspace/attachments, configuration, unit/overrides and prior application/static bundle together. Retain previous release and matching backup under restrictive permissions; test restore on synthetic/staging state before relying on it.
- Health and browser smoke after deployment: `curl -fsS http://127.0.0.1:8000/health`; verify old authorized conversation/job, existing users/membership, new login and streamed reply without exposing private content; verify revocation, new draft/protected action on test account, proxy HTTPS/origin/CSRF and disabled buffering on SSE. Inspect `sudo journalctl -u atlas -n 80` privately, redact before sharing.
- If failure: stop affected services, preserve new state separately (do not delete it), use exact README managed rollback procedure with previous release and matching backup. Never start older code over migrated state or overwrite the only current copy. Recovery may exclude post-backup activity; disclose that and obtain authorization. Drain pending file jobs before downgrade. Do not rotate secrets or reset owner unless explicitly requested.

## Exact recommended next task

**P0: resume on the reviewed development baseline, confirm owner decision on Phase 2/Hybrid and keep Milestone 5 frozen.** The next low-risk engineering action (when asked to resume) is staging/disposable qualification: reproduce scheduler contention and recovery, prove current bounded queue retry/lease/receipt rules under concurrent jobs, check phone hardware and measure controller/worker memory with representative files on a real 1 GiB limit. If owner specifically requests Hybrid implementation first, follow the approved prompt and Figma evidence one verified UI slice at a time without silently changing backend or deployment. See [TASKS.md](TASKS.md) for sequencing, acceptance conditions and safe resume prompt.

---

## Preserved historical handoff (read as dated checkpoints)

# Atlas handoff for Codex Cloud

## Current checkpoint

Atlas v0.9.3 · schema 57 · atlas-clawui. Phase 2 is ready for owner review. Start at docs/dashboard/phase-2/README.md (143eca0) and UI_REVIEW.md. Tests through b3866c1 passed including 319 Python tests and six Chromium scripts. See PROJECT_STATUS.md for live skips and the cancellation logged on fixture teardown. Main was merged into this branch at 88b4e86. No push to main or deployment.

Next collect owner feedback before Milestone 5. Qualify touch keyboards and scheduler contention on staging. Keep autonomy frozen. Build with `npm run build --prefix frontend`, run `python -m pytest -q -rs` and use `python scripts/check_surface_browser.py --screenshots /tmp/atlas-surfaces` with Chromium. Deploy the complete static build and restart the controller for the queue fix. Roll back with the prior application and matching bundle. No migration.

## Previous shell checkpoint

Dashboard redesign on atlas-clawui, application code 76a85b8, browser checks ac4eb2d. See UI_REVIEW.md for the upstream commit, screenshots and navigation map. Lit shell and React portals in frontend/src/clawui/shell.ts and shell.tsx now share one title row. Personal navigation replaces history on wide screens. Mobile uses the drawer and native section pickers. Team policies are under Team options. Avoid clipping file workbench overflow because long mobile selections became unreachable. The protected-write fixture must seed existing files and wait for approval before expecting completion.

Verified npm run build --prefix frontend, python -m pytest -q -rs (317 passed, 10 live skips) and the five browser scripts in PROJECT_STATUS.md. No deployment. Next reproduce the intermittent Queue.tick SQLite lock during concurrent use on disposable data, then qualify the static bundle on staging. Keep autonomy frozen. No migration or new dependencies.

The Milestone 4 offline release gate passed on atlas-clawui at implementation checkpoint d0e334e. The full Python suite passed 317 tests with zero failures and two dependency deprecation warnings. Nine live inference checks lacked opt-in and one live cognition check stayed frozen. A separate SQLite 3.37.2 run passed 66 focused tests with optional PDF, OCR and rendering dependencies. The production frontend build passed with a large bundle warning. Chromium at 1280px and 390px verified throttled upload cancellation and byte-identical retry, folder rename, document previews, PDF page assembly, workbook editing and export, slide image insertion, render cancellation and retry across reload, image resizing and archive operations.

Atlas v0.9.3, schema 57. The Files library supports scoped folders, rename, search, sorting, uploads, downloads and batch operations. Chat artifacts retain lineage and support revisions and saving to Files. New work uses the existing SQLite queue for bounded copies, archive operations, PDF and Office processing and image derivatives. The controller rechecks sources, membership, destination, quota and lease before committing outputs with a receipt. Restart repeats unpublished staging. Completed jobs cannot be republished by retrying the same request.

Branch atlas-clawui. See DOCUMENT_AUDIT.md for the gate matrix and PROJECT_STATUS.md for current validation. Keep autonomy and Milestone 5 paused. The latest work includes upload progress and cancellation, bounded file retries, folder rename, multiple sandbox downloads and report rendering.

app/api/library.py selects files, app/workers/library.py owns publication and app/workers/office_render.py invokes the optional renderer. app/core/document_preview.py rechecks access. frontend/src/management.tsx, chat.tsx and document-preview.tsx handle Files and artifact actions. Tests live in tests/test_library_jobs.py, test_document_index.py, test_reports.py, test_executables.py and scripts/check_chat_browser.py.

LibreOffice needed 768 MiB virtual space for Impress. Calc still exhausted address space. Keep XLSX on the ReportLab data writer. The dashboard blocked data URLs, so normalized JPEG previews use same-origin authenticated URLs. Retry previously reused stale cancelled status. useResource now clears inactive results. A stale folder name returns 409.

Run npm ci --prefix frontend and npm run build --prefix frontend. Use python -m pytest -q -rs and python scripts/check_chat_browser.py with the optional dependencies and ATLAS_TEST_OFFICE_ROOT described in README.md. Back up the database, key and workspace, deploy the matching migrations and frontend, then run python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1. Verify /health. Drain pending file jobs before a downgrade and restore the matching prior backup.

A populated schema 56 database upgraded to 57, restored from its pre-upgrade backup and upgraded again with file bytes and timestamps preserved. Nineteen document and library checks passed under a 512 MiB per-process address-space ceiling with the optional LibreOffice test deselected. The system cgroup was read-only. Production load on a 1 GB VPS and live model fidelity remain unverified.

Next run a deployment qualification with a 1 GB cgroup and representative concurrent documents on a disposable installation. Record controller and worker peaks separately. Live providers require separate opt-in.

## Previous account milestone

Atlas v0.9.3, schema 55, branch atlas-clawui. The recovered privacy checkpoint is cf031d1. Ownership transfer landed through 456085d in app/api/account.py, frontend/src/account.tsx and migrations/055_ownership.sql. Resolve privilege by role. The literal initial ID is only for bootstrap and the original deployment credential. Retain the session-bound two-party confirmation and permanent deployment-token retirement. Production SMTP delivery remains unverified.

Run npm run build --prefix frontend, python -m pytest -q -rs and python scripts/check_account_browser.py with the optional test libraries installed. Use a disposable database. The old schema 12 test tried to reverse a current database and collided with session columns. It now loads the actual historical migrations. Back up SQLite, its key and the workspace before deployment. Review README.md for transfer consequences and recovery.

The account milestone passed its disposable-installation gate. The full suite passed 274 checks with ten opt-in live tests skipped (nine inference and one frozen cognition check). SQLite 3.37.2 passed 32 focused checks. Chromium passed the account lifecycle including ownership transfer at 390px and 1280px, plus the dashboard sweep at seven widths from 360px to 1920px and initial owner setup. The production frontend built with the existing chunk-size warning. Local implicit TLS and STARTTLS SMTP passed. External email delivery and a production rollout remain unverified.

The last code and test checkpoint is edf7cd8. Next audit indexed document coverage and choose one scoped editing or conversion workflow with permission and cancellation tests. Keep autonomy frozen.

## Prior work

The [OpenClaw comparative audit](OPENCLAW_AUDIT.md) pins the two source baselines. The full offline suite passed 244 tests with ten live opt-in skips. SQLite 3.37.2 passed 18 focused checks. Chromium passed the seven-width dashboard sweep and owner setup, plus the separate chat and focused workspace workflows at 390px and 1280px. The final browser launcher uses the same interpreter as the invoking script for both controller fixtures. The first checkpoint centralizes destinations in `frontend/src/navigation.ts` and adds keyboard page and feature search. Run `python scripts/check_workspace_browser.py` after the frontend build. It passed 390px and 1280px. The legacy chat browser script exposed an outdated approval label and now passes with the current selector. Integrations now loads only the selected section in `frontend/src/operations.tsx`. The shared section catalog controls search and visibility. The browser test verifies connector checks, section reload and Back, and owner-only visibility. Chat now restores transcript following via Jump to latest. The workspace Chromium check streams a real fixture response and verifies reader scroll position and keyboard focus at two widths. Updated old browser assertions for Task approval and optional image resizing after reproducing the baseline failures. Ordinary and managed chat search now supports one optional `ATLAS_SEARCH_FALLBACK_URL` within the existing grant, with a ten-second combined deadline. The optional setting needs a distinct configured primary. Twenty-three focused tests and Chromium at 390px and 1280px passed. This checkpoint adds `web.fetch` in user-requested browser and durable chat. The new `ATLAS_WEB_FETCH_HOSTS` configuration is empty by default. Keep redirects same-host so authorization of replay uses the original host. Chromium uses disposable page fixtures and passed at 390px and 1280px. The final suite passed 259 tests with ten live opt-in skips. SQLite 3.37.2 passed 33 focused checks and the Vite build passed. The first redirect test exposed an incorrectly escaped redirect filter, which now shares the original URL validator. Next, address Milestone 4 by auditing indexed document import coverage and choosing a small conversion or editing slice.

Atlas v0.9.3 uses schema 47. The Milestone 2 core gate is qualified on disposable installations. See the audit in PROJECT_STATUS.md for deferred items and hosted qualification. The latest implementation allows an inline-approved worker to read the original attachment on the current private chat message up to 16 KiB. The worker returns small authenticated text or PNG downloads through the durable job. Local and separate worker probes, authorization and cancellation are verified. The final full run passed 241 tests with ten opt-in skips. SQLite 3.37.2 passed 54 focused checks. Vite and Chromium at 390px and 1440px passed. The unchanged Vite chunk warning remains.

Milestone 3 adds the bounded SearXNG fallback and opt-in webpage retrieval. Keep delegated OAuth and broader sandbox interchange in the backlog, and keep autonomous development frozen. Use the README setup and rollback instructions and run the offline tests with the optional MCP and document libraries for the covered adapters.

The execution safety audit is in PROJECT_STATUS.md. See `app/core/executor.py` and `app/workers/queue.py` for durable reviews and receipts. Scoped adapters need a live authorization check and a transactional publication guard. The first fixture lost guard and review metadata in a wrapper. The wrapper now preserves the full tool definition. Restart tests cover review persistence and ambiguous receipts, and revoked data is fenced during replay.

MCP management lives in `app/api/mcp.py` and `frontend/src/mcp-connections.tsx`. `app/tools/mcp_transport.py` owns endpoint pinning and local isolation. `app/tools/mcp.py` binds explicitly granted read-only tools to interactive and queued execution. Install the optional SDK with `requirements-mcp.txt` or installer option `--mcp`. The production frontend built with Vite's existing chunk-size warning. Chromium passed MCP and skill management workflows at 390px and 1440px. The full suite passed 205 checks and skipped ten opt-in live tests. SQLite 3.37.2 passed 19 focused checks for skills, MCP, durable execution and migrations. Live model calls and production load qualification require separate authorization.

A previous checkpoint adds explicit skill selection through the chat composer and `RunPrompt.skill_id`. The selected skill overrides automatic matching and its current scope is checked at run admission and queued execution. The suite passed 210 tests with ten opt-in live checks skipped. SQLite 3.37.2 passed 16 focused checks. Chromium verified the picker in background chat at 390px and interactive chat at 1440px.

The preceding checkpoint adds approval-bound custom HTTP POST tools. `app/tools/custom_http.py` handles bounded flat JSON schemas, live grant checks and pinned transport. `app/api/custom_http.py` holds owner management. Grant and tool revisions bind review to the saved definition and scope. The adapter is exposed only in durable ordinary chat and uses the existing receipt, approval and cancellation paths. `frontend/src/http-tools.tsx` handles setup, grants and activity. Configure exact endpoints through `ATLAS_CUSTOM_HTTP_ENDPOINTS` and grant `custom_http.call`. Chromium at 390px and 1440px confirmed the workflow, including actual POST dispatch. The disposable controller process peaked at about 87 MiB after two calls. The full suite passed 209 tests with ten opt-in live checks skipped. SQLite 3.37.2 passed 23 focused checks for custom HTTP, MCP, skills and durable execution. An initial browser check found the owner option disappeared during recipient loading. Keep the owner option stable. The shared transport must retain a separate stdio wire limit, and historical migration fixtures must drop the schema 37 tables before simulating the older database.

The preceding checkpoint adds approval-only MCP grants using the existing durable inline review and receipt engine. Schema 38 preserves read grants. Inspect `app/tools/mcp.py`, `app/api/mcp.py` and `frontend/src/mcp-connections.tsx`. Protected calls use the new `mcp.call` permission and run in durable jobs. The scope and epoch fence stale approvals. The stable receipt identity prevents replay under a new grant. Tests use the MCP SDK's disposable server and deterministic model transport. Chromium passed at 390px and 1440px, SQLite 3.37.2 passed 22 focused checks, and the fixture controller peaked at 94 MiB RSS. The full suite passed 211 tests with ten opt-in live checks skipped. Integrated checks passed without needing a transport or approval API rewrite.

The previous checkpoint adds digest-pinned Python programs. `app/tools/local_execution.py` runs the approved bytes in a temporary Bubblewrap sandbox using the existing seccomp policy. `app/api/executables.py` manages owner probes and personal/project grants. The first test expected only HOME and LC_CTYPE. Bubblewrap also sets PWD inside the sandbox. Keep the strict environment allowlist and test that each run gets fresh scratch space. Chromium passed at 390px and 1440px, and eight focused SQLite 3.37.2 checks passed. The fixture controller peaked at 81 MiB RSS, excluding the child process. The full suite passed 213 tests with ten opt-in live checks skipped.

A previous checkpoint adds owner-only pinned Git skills in `app/tools/git_skills.py`, `app/api/skills.py` and `frontend/src/skill-catalog.tsx`. Set `ATLAS_GIT_SKILL_SOURCES` to deployment-owned bare mirrors, exact commits and package directories. Reuses schema 39 and the disabled-import workflow. Keep mirror fetches under operator control. Git checks use local disposable repos. Tests explicitly cover a moved HEAD, replacement with revoked grants, links, submodules and unapproved sources. Chromium verified import, reference review, enablement, pinned replacement and removal at 390px and 1440px. The local controller fixture peaked at 80 MiB RSS, excluding Git subprocesses and Chromium. SQLite 3.37.2 passed six focused checks. The full suite passed 215 tests with ten opt-in live checks skipped. The added owner reference preview also passed focused checks after the full run started.

The previous checkpoint adds managed-agent grants for read-only MCP and skills. Use `app/api/agents.py`, `app/tools/mcp.py`, `app/tools/skills.py`, and `app/api/runs.py` for the policy and `frontend/src/managed-agents.tsx` for management. Schema 40 leaves existing grants unchanged. For managed chat, keep user permission, current agent publication and agent grant revalidation in the same publication transaction. Existing managed conversations are private, and schedule and cognition code paths are untouched. The first browser fixture selected the navigation label instead of the agent combobox. Using the exact combobox role fixed the fixture. Chromium passed 390px and 1440px, and SQLite 3.37.2 passed 16 focused checks. The local controller peaked at about 97 MiB RSS. The full suite passed 217 tests with ten opt-in live checks skipped. The additional in-flight revocation assertion passed separately.

The previous checkpoint adds managed approval-only MCP. Review resolves the agent through the durable job and binds both grants to the request. The denial test must wait for the first run to finish before starting another in the same conversation.

The previous checkpoint adds bounded MCP discovery and prompt arguments. See `app/tools/mcp.py`, `app/api/mcp.py` and the MCP connection screen. Discovery and live verification share pagination limits. Owner prompt previews match the saved name and the live argument schema. The old prompt list remains usable.

The previous checkpoint adds method-bound HTTP tools under `ATLAS_CUSTOM_HTTP_METHODS`. Existing POST configuration and encrypted credentials are compatible. GET is fixed-URL with no inputs and follows explicitly granted read policy. All write methods require durable review. Five focused HTTP tests and Chromium at 390px and 1440px passed.

The prior checkpoint adds managed HTTP and executable grants. The grant maps live in `app/core/agent_capabilities.py`; the API and dashboard reuse managed capability management. Browser execution used real Bubblewrap with deterministic inference. A full test process started at schema 42 picked up the new schema 43 migration during execution, yielding stale fixture assertions. Run the full suite against a fixed migration directory when working on subsequent checkpoints.

The previous checkpoint adds bounded YAML support to `app/tools/skills.py` and package metadata to owner review. PyYAML is part of the controller requirements. Existing installed skills remain readable. The new fixture checks multiline metadata and rejects aliases, tags and duplicate keys. Seven focused tests, eight SQLite 3.37.2 checks and Chromium at 390px and 1440px passed.

The previous checkpoint adds exact 24-hour reusable approvals for personal, opt-in verified read-only MCP tools. `app/api/writes.py` manages approval and revocation. The queue uses an exact argument digest and atomically checks the saved allowance when reserving dispatch. Scope or definition changes invalidate the binding. Twenty-four focused tests, 13 SQLite checks and Chromium at 390px/1440px passed. The scheduler emitted its existing task cancellation message during fixture teardown.

The previous checkpoint adds optional reviewed Python execution. Set `ATLAS_PYTHON_SANDBOX=1`, test the profile, and grant personal access under Approved executables. `app/tools/local_execution.py` uses the existing worker with a reduced mount set and default-deny syscall policy. Bubblewrap initialization required wait syscalls for the isolated init process. No child-process creation is allowed in the program.

The previous checkpoint adds a separately enabled and granted shell profile using the same strict worker. Preserve the existing Python profile version when the syscall policy stays unchanged. The worker runs shell built-ins and denies process creation.

The previous checkpoint lets approved source calls name a bounded stdout download. Reuses the durable artifact source and download path. The old approval and receipt identity is preserved when the optional output name is omitted. The API history fixture must request include_ids to see downloads.

The previous checkpoint accepts inert Python and shell package scripts in `scripts/`, with source previews in the skill owner view. Explicit selection in personal background chat can bind a script call to its installed version. The durable approval handler rechecks that version and the sandbox grant. Existing text packages and on-demand guidance remain compatible.

The prior checkpoint adds OAuth client credentials for remote MCP. Configure `ATLAS_MCP_OAUTH_ENDPOINTS` with exact resource-to-token URL bindings. Credentials are encrypted and route-bound. The OAuth and resource traffic reuse pinned egress, and the bearer never enters the database. Pin changes require re-entering credentials.

The previous checkpoint supports legacy MCP SSE with the SDK. `ATLAS_MCP_SSE_ENDPOINTS` pins a same-origin message endpoint and the saved configuration records its exact URL. The SDK session query is bounded and omitted from HTTPX logs. Reject mismatched ports, query keys and message paths.

The previous checkpoint adds an owner capability inventory in `app/tools/capability_inventory.py` and Integrations & Connectors. It shows ordinary-chat policy and scoped grants without invoking any capabilities. API scope tests and Chromium at 390px and 1440px passed.

The latest checkpoint adds four archived versions per imported skill through schema 47. Restores preserve the prior package and create a new disabled version without carrying over grants. Focused API, SQLite and Chromium checks passed.

The latest checkpoint adds a separately deployable worker for reviewed source. Use app/workers/sandbox_api.py and app/tools/remote_execution.py. The worker runs the existing sandbox and cancels on disconnect. Configure the exact URL and a dedicated token as described in README.

The latest checkpoint supports approved raw PNG stdout as a chat download. Pillow re-encodes bounded static pixels before checkpointing. Text artifact behavior is preserved. Managed private background chat now uses live personal and managed-agent revision checks for reviewed Python, shell and skill scripts. The first regression fixture used an invalid background request field. The correct request uses execution=background. SQLite 3.37.2 and Chromium checks passed. Inert PNG skill assets now work in ZIP and pinned Git packages. Use the optional Pillow dependency. The original asset test sent a streaming provider fixture to the non-streaming chat route. Use the corresponding non-streaming fixture. Browser review and scoped download tests passed. An initial full suite run caught test log configuration leaking from disposable Uvicorn servers into the Discord diagnostic checks. The fixtures now leave the process-wide logging configuration alone. Fourteen ordered regression tests passed. Separate process measurements after a sandbox probe were 68 MiB controller and 47 MiB worker high-water RSS, excluding the child. The latest checkpoint lets approved source read the current private chat attachment with a live permission check, up to 16 KiB. The fixed-profile input ceiling remains 4 KiB. The first max-size fixture exposed that shared ceiling and the reviewed profile now applies its own limit. The latest qualification totals are in the milestone audit.

For local qualification run `.venv/bin/python -m pytest -q tests/test_managed_capabilities.py tests/test_git_skills.py tests/test_executables.py tests/test_custom_http.py tests/test_skills.py tests/test_mcp.py tests/test_durable_chat_tasks.py tests/test_sqlite_compatibility.py` and `npm run build --prefix frontend`. Follow README for deployment, including the optional MCP SDK and approved endpoint or stdio profiles.

## Earlier checkpoints

Atlas v0.9.3, schema 33. User-requested jobs and browser chat share the SQLite queue. Read `app/api/runs.py`, `app/workers/queue.py`, `app/core/controller_limits.py` and `app/tools/job_documents.py`. The controller saves the initial context, atomically reserves tool batches and can promote a run before its first eligible batch is dispatched. The approval wait preserves active time. Publication of a durable reply, job success and generated artifacts is transactional. Drafts and short artifact source persist in SQLite and are removed when their chat is cleared. Autonomy stays frozen.

The final build, seven-width dashboard sweep and focused 390px/1280px chat workflows passed. The offline suite passed 196 cases and skipped ten opt-in live cases. SQLite 3.37.2 passed 32 cases. The manual retry regression also passed separately on both runtimes. The first SQLite 3.37.2 run used Python 3.12 optional libraries with Python 3.13, so ReportLab could not load Pillow. Installing optional libraries for the matching interpreter fixed that. The first full-suite run caught a malformed-response cooldown regression. Malformed responses now retain the existing cooldown while token exhaustion can immediately fall back. Run `npm run build --prefix frontend` and `.venv/bin/python -m pytest -q tests/test_durable_chat_tasks.py tests/test_jobs.py` to check execution, with ReportLab and pypdf installed for PDF coverage.

Next, extend durable staging to streamed attachment copies and ZIP output. Start with a restart test that interrupts a large copy between committed chunks and verifies resumption at the last UTF-8 boundary without duplicate bytes or retained files after chat deletion. Keep Milestone 1 active and apply the README backup and upgrade instructions before deploying. Live provider qualification requires explicit authorization.

Atlas v0.9.3 remains on schema 31. The chat-first update adds first-send titles, sidebar and mobile history, private history clearing, role-grouped navigation, and an in-chat approval flow. `frontend/src/chat-history.tsx` owns history controls, `app/api/conversations.py` owns scopes and clear, and `app/tools/scoped.py` and `app/api/writes.py` validate the new-personal-file grant and review waits. Existing null-conversation transcripts stay accessible under Earlier chats, with no schema rewrite. Explicit `ATLAS_TOOL_PERMISSIONS` lists need the optional `files.create` grant to enable direct personal creation.

The deployed app was viewed in mobile and desktop Chromium through sign-in. The authenticated checks used disposable accounts, mocked inference and a real PDF renderer. The production build passed with the existing Vite bundle warning. The full Python suite passed 187 tests with ten opt-in live checks skipped. The 27 SQLite 3.37.2 checks, 390px/1280px chat workflows, seven-width dashboard sweep and owner setup passed. The broader browser fixture retains its no-image-resize configuration. A first focused run omitted optional PDF libraries from the fixture subprocess. Passing through the test environment fixed that. A first dashboard sweep exposed a fixture that assumed every model request carried plain text. It now handles image messages too.

Next, qualify recovery for user-requested jobs across a controller restart. Inline approval already resumes live browser runs, and an interrupted controller still ends that run. Start with the durable job regression noted below. Build with `npm run build --prefix frontend` and run `.venv/bin/python scripts/check_chat_browser.py` with reportlab installed for PDF verification. Follow the README to deploy. Autonomy development remains frozen.

Atlas v0.9.3, SQLite schema 31. Development now follows the [v1.0 assistant roadmap](ROADMAP.md#development-order-for-v10) and targets a single lightweight controller on approximately 1 GB RAM. The latest task updated priorities and status. Autonomous agents, experimental cognition, self-directed goals, motivation systems, independent research loops and proactive heartbeat are frozen until explicitly requested. Existing runtime behavior, schema, records and owner controls carry forward. The current checkpoint was validated as documentation only. The most recent runtime verification is below.

Next, review user-requested agent job restart recovery in `app/workers/queue.py`, `app/core/executor.py`, `app/core/execution_limits.py`, `app/api/jobs.py` and `tests/test_jobs.py`. Start with a regression that restarts the controller after a committed tool action and verifies preserved quota counters and a single durable side effect. Compare with interrupted chat-run handling in `app/api/runs.py`. Run `.venv/bin/python -m pytest -q tests/test_jobs.py tests/test_executor.py` for the first runtime slice. Use the README upgrade procedure for deployment and backup.

Atlas v0.9.3 and schema 31 harden cognitive decision generation and recovery. `app/core/decision_format.py` defines action schemas and validates responses locally. `app/workers/cognition.py` allocates time across routes, allows one corrective attempt, records provider responses separately from validated decisions and committed actions, and cools down routes after repeated invalid outputs. `migrations/031_cognitive_route_reliability.sql` is additive. The cognition dashboard displays route reliability and sanitized diagnostics. SearXNG readiness and authorization gate search-dependent planning.

The first live trials exposed an infobox-only SearXNG result, invalid nested note arguments, and an objective validator that rejected a valid approved topic when it was phrased differently. The adapter now accepts cited infobox sources, supported routes get a native schema, and the worker binds goal authorization to the exact approved topic. The successful disposable run used real NVIDIA Nemotron 3.5 Lightning and SearXNG. With the browser closed, the agent chose an approved topic, searched it, saved a sourced note, recorded an evidence-linked lesson and selected a second topic in eight inference attempts. The test ends at second goal selection. OpenRouter and AI Horde decision handling have fixture coverage, and the deployed Blaze installation remains unverified.

The production build passed with the existing Vite chunk warning. The ordinary suite passed 185 tests and skipped ten opt-in live cases. The separate live cognition test passed, as did 32 focused checks on SQLite 3.37.2 and the Chromium suite at seven viewport widths. To repeat the live test, configure a free NVIDIA or OpenRouter route and a working SearXNG URL, then run `ATLAS_LIVE_COGNITION=1 .venv/bin/python -m pytest -q -s tests/test_live_cognition.py`. Production Blaze qualification remains deferred.

Atlas v0.9.3 and schema 30 now support owner-granted SearXNG in managed chat. Previously that path only registered static tools, so Atlas never offered search to the model. The shared adapter normalizes diagnostics for chat, cognition and connection checks, skips bad hits, and bounds each request. See `app/tools/integrations.py`, `app/api/runs.py`, `frontend/src/managed-agents.tsx` and `tests/test_phase5.py`. The configured connector and installation restrictions still apply. No schema migration or dependency was added.

The production build, 174 backend tests, 22 SQLite 3.37.2 tests and Chromium at seven widths passed. The browser verified the owner grant and a managed chat’s use of a search result on mobile and desktop. The first denial fixture tried to emit a tool call with no advertised tools. It now verifies that the search tool is withheld and no request reaches SearXNG. Nine live inference checks were skipped.

Next, deploy the updated app, verify **Integrations → SearXNG → Test SearXNG connection**, grant the search tool to Blaze, and try a tool-enabled chat. The production endpoint was outside this test run. For local checks use `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py`.

The sidebar footer displays the Atlas version through the existing authenticated browser session responses. See `app/api/browser.py`, `app/core/web_identity.py` and `frontend/src/clawui/shell.ts`. The frontend and backend should deploy together. No database migration or environment variable is required for the footer.

The production build, 170 backend tests and Chromium at seven viewport widths passed. Browser assertions compared the footer with the server’s version and checked the mobile drawer and collapsed sidebar. Nine opt-in live inference checks were skipped.

Atlas v0.9.3 runs schema 30. The private experimental worker may choose one goal per approved topic, search the configured SearXNG endpoint, commit its own research and journal documents and carry forward separately labeled inferred lessons. See `app/core/self_directed.py`, `app/workers/cognition.py`, the cognition API and dashboard, and `tests/test_self_directed_cognition.py`. Independent capabilities are opt-in. Current policy and file revisions are checked before committed writes. Search snippets remain untrusted and only owner-approved terms reach the connector. Existing review proposals remain separate. Source URL sanitization strips query and fragment values while storing public provenance.

The previous worker stopped scheduling after three failures and let reflections repeat without new evidence. Schema 30 wakes stranded active goals and adds capped retries, slower configuration recovery, a reflection watermark and evidence-based replans. The controller remains one process. Direct page retrieval, arbitrary autonomous filesystem actions and nonapproved primary topics are outside the current scope.

The production build, 170 backend tests, 24 focused SQLite 3.37.2 tests and Chromium at all seven widths passed. The model and search fixture drove a background lifecycle with no browser session. Browser automation verified the experimental controls and search provenance. Nine opt-in live tests were skipped. The older schema rollback fixture initially left schema 30 tables in place. Removing those tables before replay restored a faithful upgrade test.

Next, back up and upgrade the deployed Atlas controller, then qualify the experimental lifecycle with an explicitly authorized provider and configured SearXNG connector. Enable the independent settings through **Cognition → Settings**. Run `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py`.

Atlas v0.9.3 and schema 29 now expose worker counts, waiting jobs and queue ETA for AI Horde model browsing. `app/providers/ai_horde.py` validates public catalog counts and `app/providers/catalog.py` projects metadata for chat and provider setup. `frontend/src/model-availability.ts` formats the values for both controls. Zero-worker entries are excluded, missing queue metrics display as unknown, and saved inactive models remain configured. The chat snapshot expires after 15 seconds. A public catalog check returned 15 active models with both queue values. No migration or new setting is required.

The production build, 165 backend tests, 25 focused SQLite 3.37.2 tests and Chromium at seven widths passed. The 390px browser case checked the worker count, queue and ETA in settings and chat. Nine hosted inference checks were skipped.

The public dashboard returned HTTP 200, but SSH to its host on port 22 was refused from this workspace. The live deployment needs an authorized host session. Next, follow the README’s Atlas upgrade procedure and verify both AI Horde model pickers against the production catalog. Run `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py` for local verification.

Atlas v0.9.3 still uses schema 29. AI Horde model switches through `app/api/provider_setup.py` re-encrypt the saved credential for the newly selected model on the same official host. The native adapter in `app/providers/ai_horde.py` waits for queued requests under the separate `ATLAS_AI_HORDE_TIMEOUT_SECONDS` deadline, retries transient polls of the same job and cancels timed-out jobs. `app/api/runs.py` stores sanitized failures for the chat notice. Trusted workers, validated backends, deployment pins and exact-route protections still apply. No schema or dependency changes.

The regression fixtures cover saving the alternate model with the credential field blank, polling through a temporary outage, waiting beyond the generic routing timeout, cancelling a stalled job, and exposing safe chat errors. Initial browser verification found that the new selection assertion matched the settings row and the routing summary. The assertion now targets the settings row’s model value.

The production build, 165 Python tests, 25 focused SQLite 3.37.2 checks and Chromium at seven viewport widths passed. At 390px, the browser saved a new model with the key field blank, received a queued reply and showed an unavailable-worker error using fixtures. Nine opt-in live checks were skipped. The live deployment still needs the updated build and validation against its provider configuration.

Next, rebuild and restart the deployed controller, switch between two catalog choices with **Replace API key** blank, and qualify a live queued chat with an explicitly authorized test. Run `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py`.

Atlas v0.9.3 still runs schema 29. The current conversation checkpoint adds **Browse models** to the chat composer. See `app/providers/catalog.py` for bounded discovery, cache and route selection, `app/api/conversations.py` and `app/api/runs.py` for chat scope and runtime enforcement, and `frontend/src/chat-models.tsx` for searchable provider groups. OpenRouter offers free IDs and AI Horde offers available chat workers when unpinned. Managed agents and exact-model deployments keep their approved choices. The original route selector, member-scoped overrides and saved conversation defaults still work. No migration, environment variable or dependency was added.

The `test_chat_catalog.py` fixture covers member authorization, catalog filtering and caching, unavailable providers, agent and deployment pins, and routing a chosen OpenRouter and AI Horde model. The initial checks exposed an OpenRouter fixture using a nonofficial origin and an AI Horde run polled from the wrong account. The fixtures now use the official hostname, a valid queued-job UUID and the sender’s authorization.

The production build, 164 backend tests, 31 focused SQLite 3.37.2 tests and Chromium at all seven widths passed. The mobile shared-chat flow used a discovered alternate model with a regular member account. Nine live inference tests require opt-in and were skipped. The current deployment still needs the updated build and live-provider qualification.

Next, build the frontend and restart the deployed controller. As a member, open Chat → Browse models, search each enabled provider and send a test message to an approved live route once live inference is authorized. Run `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py` before deployment.

Atlas v0.9.3 still runs schema 29. The latest checkpoint adds native queued AI Horde chat. Configure the model and key directly in Model Providers, or set `ATLAS_AI_HORDE_MODEL` to pin the model. The provider card is available with the environment setting blank. See `app/providers/ai_horde.py`, the provider setup and routing code, and `tests/test_ai_horde.py`. The host is pinned. The encrypted key is bound to the saved route and sent only for submission. Known request IDs support best-effort cancellation. The adapter returns complete text and relies on existing routing for fallback. AI Horde needs trusted chat worker availability. Public discovery was checked live and generation is covered with mocks.

The production build passed, as did 162 backend tests, four focused SQLite 3.37.2 checks, the seven-width Chromium sweep, and dashboard-only AI Horde setup at 390px and 1280px. Nine hosted inference checks were skipped. The existing Vite bundle size warning remains.

Next, qualify one live queued chat on the deployment’s selected model using an explicitly authorized test key. Run `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py` before shipping changes. No schema migration or new dependencies are required.

Atlas v0.9.3 still runs schema 29. The latest checkpoint adds owner-configurable lightweight, primary and advanced inference settings. See `app/core/cognition.py`, `app/workers/cognition.py`, provider capability and response adapters, and `frontend/src/cognition.tsx`. Tier limits apply to a request-local provider copy. An explicit tier output cap can exceed the managed-chat default while remaining bounded by the provider and shared daily budgets. Lightweight defaults to thinking off for supported models. The worker preserves fallback and records sanitized per-attempt failures. No new database tables, dependencies, or environment variables are needed.

The production build, 159 backend tests, 24 SQLite 3.37.2 checks, and Chromium at seven viewport widths passed. Nine opt-in live checks were skipped. The first browser pass found stale settings when the modal reopened immediately after save. Loading the settings on modal open corrected it. NVIDIA and Gemini were verified against documented payloads with mocked responses. Live provider execution remains pending.

Next, qualify NVIDIA and Gemini request fields with explicit live-test opt-in and keep any provider-specific defaults separate from the shared router policy. Then consolidate cognitive proposals in the main Approvals view. Build with `npm run build --prefix frontend` and validate with `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py`. The existing single-controller deployment applies.

Atlas v0.9.3 runs schema 29. The owner may grant a cognitive goal one workspace filename and enable drafting per agent. The worker prepares exact text and stores the observed revision with its checkpoint. **Assistant → Cognition → Agent workspace** provides review, download and removal. See `migrations/029_cognitive_workspace.sql`, `app/core/cognitive_workspace.py`, the cognition API and worker, and `frontend/src/cognition.tsx`. Approval commits text and its receipt together in SQLite. The personal and project filesystem workspaces are unchanged. Retries return a stored result. Stale reviews conflict and never overwrite a newer file. Drafts are small text documents and cannot be executed or sent externally.

The production build, 149 backend tests, 24 focused SQLite 3.37.2 checks, seven Chromium widths, and focused chat and legacy approval checks passed. Nine opt-in hosted checks were skipped. The first browser sweep found that its Settings locator matched the navigation group as well as the controller button. Scoping the locator to the main panel fixed it. Real hosted inference and VPS qualification were outside this run.

Next, consolidate the owner’s pending cognitive proposal list with the existing Approvals navigation while preserving the agent-scoped API boundary. Qualify backup and restore for schema 29 on the target deployment. Run `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py`. The existing README single-worker startup applies. No new environment variables or dependencies.

Atlas v0.9.3 runs schema 28. This checkpoint adds persistent experimental cognition for managed agents. The owner authorizes goals, admits new evidence, curates a learned profile and controls the worker from **Assistant → Cognition**. `app/workers/cognition.py` claims and checkpoints goals. `app/core/cognition.py` owns scope, validation, recall and the activity journal. `app/api/cognition.py` exposes owner actions. `app/workers/queue.py` emits same-agent terminal job status in the result transaction. Cognitive work is restricted to local reasoning, clock and calendar. Private conversation context is excluded. Completion is a model assessment with evidence, and token telemetry records reservations and compatible-provider counts with reporting coverage.

The production build, 146 backend tests, 21 SQLite 3.37.2 checks, and Chromium at all seven widths passed. Focused chat and approval checks passed at 390 and 1280 px. Nine opt-in hosted tests were skipped. The initial browser run crossed a rebuild and failed to load the updated Cognition view. It passed against a stable production build. Live Discord and provider checks and target-VPS measurements remain open.

Next, add agent IDs to workspace and approval records and design idempotent write receipts before allowing autonomous writes. Keep all external integrations behind independently authorized, scoped event sources. Qualify on real free routes and the target VPS when those are available. Run `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py`. Deploy with the existing README single-worker command. Schema 28 adds no dependencies or environment variables.

Atlas v0.9.3 runs schema 27. The managed-agent checkpoint adds an owner-only registry, authenticated discovery, publishing and user grants, a default for new private browser chats, route chains, private notes and isolated attachment tools, and owner-only interval jobs. See `migrations/027_agents.sql`, `app/api/agents.py`, `app/core/agents.py`, `app/api/runs.py`, `app/workers/queue.py` and `frontend/src/managed-agents.tsx`. Existing histories use the legacy assistant. A revoked or retired agent's linked private transcript remains in SQLite. Users can delete their own threads. Managed jobs have no tools or access to user context. Existing approval and workspace services key operations on user and project, so managed agents cannot use those write and integration paths yet.

The production build, 141 backend tests, 16 SQLite 3.37.2 checks, all seven Chromium widths, and focused chat and approvals checks passed. Nine opt-in hosted tests were skipped. Initial validation caught a stale scheduler variable and an ambiguous mobile test selector. Both were corrected. Vite still warns about the main bundle size.

Next, carry the agent ID through workspace and approval storage and add fixtures proving an approval from one agent cannot authorize another agent’s write. Then qualify with live free providers and the target VPS before exposing new autonomous capabilities. For development run `npm ci --prefix frontend`, `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` and `.venv/bin/python scripts/check_stitch_browser.py`. Use the existing README single-worker command and environment when deploying. The managed-agent checkpoint adds no dependencies or environment variables.

Atlas v0.9.3, schema 26 adds durable extractive summaries for named conversations. See `app/memory/conversation_summary.py` for incremental backfill, bounded storage and source selection, `app/core/team.py` for same-transaction publication with completed replies, and `app/memory/context.py` for context budgeting. Revisions read only evidence predating the revised turn. Summaries retain terminal tool labels, with no raw tool results. Current limitations include the fixed recent-turn window, bounded revision backfill and unnamed histories. The existing browser and API transcript routes remain usable. Validation passed with the production build, 133 offline tests, 11 SQLite 3.37.2 tests, 15 focused tests with the optional document libraries, all seven Chromium widths, and focused chat and approval checks. The base suite skipped nine hosted checks and three optional-library checks. Next, qualify schema 26 on the target VPS and verify compatibility with live free provider routes, then evaluate scoped raw tool-result retention. Run the README build and test commands.


Schema 25 adds persistent FTS5 indexes for bounded document sections and restart-safe pending turns for automatic memory. `app/core/office_extract.py` bounds ZIP processing and extracts Office text, table rows and slide provenance. `app/core/pdf_worker.py` is optional and uses a resource-limited subprocess. `app/tools/document_index.py` handles authorization and indexes completed results. The memory context builder retrieves authorized indexed snippets only for tools-enabled runs and jobs. The export tool can convert the indexed projection to TXT or Markdown and reports when its source index is partial. Originals and artifacts keep their chunked SQLite storage; extraction uses anonymous temporary files. PDF text, not OCR, is supported. The first browser check surfaced an index-status rendering gap in the attachment list. The final build displays the persisted state. True semantic memory extraction, exact token counts, persistent long-history summaries, full tool-result preservation and visual document conversion remain open.

Validation passed with 130 backend tests, nine opt-in hosted skips and three optional-library skips. Twelve focused tests passed with optional dependencies loaded. On SQLite 3.37.2, 18 passed and one optional test was skipped. The production build, seven Chromium viewport checks, and focused desktop/mobile chat and approvals checks passed. The tests covered restart-safe extraction, ZIP traversal and expansion rejection, isolated PDF parsing, text export, exact 50 MB text copy, preservation of resized originals and scoped recall. Vite still warns about the main chunk size.

Next, qualify hosted provider and VPS behavior with the optional document packages, then extend extraction beyond the present per-file bounds without loading large documents into the controller process. Use the README build and test commands.


Schema 24 adds bounded text attachment inspection, optional image derivatives and rich formats, and streamed artifacts. See `app/tools/document_sections.py`, `app/tools/artifact_batch.py`, `app/tools/rich_output.py` and `app/core/image_preview.py`. The default controller has no new mandatory dependencies. Optional PDF/XLSX/PPTX output and image resizing use `requirements-documents.txt`. The generated-file size and storage quotas are deployment settings, and aborting a run leaves no partial attachment. The backend suite passed 126 tests and skipped nine live and two optional tests. The optional suite passed rich output and image derivative checks. Next, implement bounded rich input extraction and index searchable sections with provenance.


Schema 23 adds automatic memory. See `app/memory/automatic.py` for conservative local capture, `app/memory/context.py` for scoped context budgeting and extractive compaction, and `/v1/memories/settings` for persisted policy. The Memory dashboard exposes capture, frequency, budget, recall count, retention and note activity. Capture starts disabled and is applied only to completed current turns. Keep manual notes, original transcripts and saved job tool checkpoints intact. Next, add permission-scoped file section tools, then richer extraction and incremental generation. Use the README build and test commands. The production build, focused memory suite and Chromium at 390px and 1440px passed. Nine opt-in provider tests were skipped.


Atlas v0.9.3 and schema 22 support chat uploads up to 50 MB. `app/core/attachments.py` stages a bounded stream and saves it with `app/api/conversations.py` in SQLite chunks. The existing authorized download route streams originals and handles pre-migration blobs. `app/api/runs.py` applies a UTF-8-safe 64 KiB prefix to text files larger than 1 MiB. Larger images can be saved for download and the 1 MiB cap remains for model analysis. The browser exposes **Save to chat** and contextual size messages. The review fixed the Agent menu by grouping behavior and documents, placing memory under Workspace, moving workflows under their own heading, and separating assistant preferences from tool policy and ceilings. The focused browser check found that renaming the assistant page changed command palette ranking for a query of “Settings.” Exact page matches now come first. The viewport script now opens Tools & limits before checking the restrictions for read-only project members.

The production build, 121 backend tests, twelve targeted SQLite 3.37.2 tests and all seven Chromium widths passed. Nine opt-in live checks were skipped. Focused chat and approvals passed at 390px and 1280px with the final command palette ordering. The local Uvicorn 50,000,000-byte round trip matched SHA-256, with controller peak resident memory of about 62 MiB during the check. Existing attachment data was verified through a schema-21 upgrade fixture.

Build and run with the README commands. Deploy migration 022 using the existing staged update instructions. The proxy must accept 50 MB request bodies. Test the target VPS's upload and disk headroom before raising proxy limits further. Next, qualify schema 22 with backup and rollback on the target deployment.

Atlas v0.9.3 and schema 21 implement the owner-only Agent Documents library, first-message uploads and file downloads from model tool calls. See `app/api/agent_documents.py`, `app/core/agent_documents.py`, `app/agent_defaults/`, `app/api/runs.py`, `app/tools/artifacts.py` and `frontend/src/agent-documents.tsx`. The library protects AGENTS.md, TOOLS.md, IDENTITY.md, SOUL.md, USER.md and MEMORY.md. Owner changes are stored in SQLite, and active documents are installation-wide model context. Existing identity and persona settings still govern the structured documents. Artifacts commit with completed replies and require the effective file proposal grant. The separate workspace approval path remains in use.

The production build, 119 Python tests and all seven Chromium widths passed. Nine opt-in live checks were skipped. Eighteen targeted tests passed on SQLite 3.37.2. A focused rerun verified that cancellation discards staged files. The first browser sweep found that reopened editors could initialize from stale text. Mounting the detail request with the editor fixed the issue. One approval sweep logged an intermittent scheduler SQLite lock while both approval checks completed. The retry passed without that log.

Build and run with the README commands. Deploy the bundled Markdown directory along with the application and migrations. PDF and Office ingestion and messaging-channel delivery are pending. Next, qualify the schema 21 deployment with backup and rollback on the target VPS, then evaluate bounded PDF ingestion and download support.

The current checkpoint fixes Atlas assistant introductions. The existing Agents settings generate downloadable `IDENTITY.md` (name and purpose) and `SOUL.md` (tone and Markdown directives). `app/core/agent_settings.py` renders the documents for both downloads and system context. Existing scopes and settings storage are reused. Ordinary workspace files cannot change the persona. Standalone English identity queries get a local response tagged `atlas/identity`, persisted normally for scoped sessions and browser runs. Discord and new agent jobs use the same rule. Compound prompts, attachments and model questions retain normal inference. Previous replies and job checkpoints remain intact. No migration or environment setting is required.

The initial browser test wrote its identity reply to private default history. Later viewport checks expected empty default history, so the identity test now uses a named conversation. The memory regression test now checks recalled notes after the system message. The production build and 117 Python tests passed with nine opt-in live tests skipped. Thirty-six targeted tests passed on SQLite 3.37.2. All seven Chromium widths passed, including download and introduction checks at 390px and 1440px. Focused chat and approval checks also passed. Use the README validation commands and the existing v0.9.3 deployment procedure. Next, show the selected model's applicable limits and Atlas output cap in the conversation route picker.

The chat and shared dashboard shell have been refined. See `frontend/src/chat.tsx`, `frontend/src/styles.css` and `frontend/src/clawui/shell.ts`. Public ChatGPT and Duck.ai screens served as visual references for reducing chrome. Atlas uses its own palette and layout. The closed mobile drawer used to dim chat because the global disabled-button opacity applied to the backdrop. The backdrop now stays hidden until the drawer opens and the focused browser suite checks it. The TypeScript/Vite build, all seven Chromium viewport checks, and focused desktop and mobile chat and approvals checks passed. Python reported 116 passed and nine opt-in tests skipped.

Production stabilization adds schema 16 for the legacy SQLite run timestamp default, an Ubuntu systemd deployment script, and sanitized Discord connection diagnostics. See README for upgrade instructions for deployments that used `start_atlas.py`. Use the real production data path and preserve the pre-upgrade database and installation key. The hosted VPS was outside this development validation. Standard and SQLite 3.37.2 Python suites each passed 112 tests with nine live checks skipped. The first custom build of 3.37.2 lacked JSON1 and failed startup as intended. Rebuilding with JSON1 and FTS5 passed. A real cross-version test migrated a legacy database from 3.51.1 to 3.37.2. Systemd is unavailable in the development container. The installer preflight and clean production asset build passed. Chromium passed seven viewports and focused chat and approval checks. Markdown tables and whole-response copying use the existing renderer with a GFM plugin. Vite warns about the primary chunk size.

Discord natural text modes are implemented in `app/interfaces/discord_bot.py` and managed in Integrations. Existing installations default to slash commands after migration 17. Guild mentions in linked channels reply by DM after checking the Discord account and project binding again. Automatic guild replies and attachments in ordinary messages are outside this slice. The production build passed, along with 114 Python tests and all seven Chromium viewports. Nine opt-in provider tests were skipped. Eleven targeted tests also passed on SQLite 3.37.2. Mode selection and reset were exercised at 390px and 1280px against a Discord fixture.

Schema 18 adds Discord account linking in Account settings. `app/core/discord_identity.py` issues and verifies one-time challenges, `/atlas_link` redeems them from the expected Discord ID, and Team can revoke eligible links. Existing mappings are preserved. Live bot qualification remains pending. The production build, 116 Python tests and the seven-viewport Chromium sweep passed. Nine opt-in provider tests were skipped. Three targeted link and migration tests also passed on SQLite 3.37.2.

Schema 19 adds scoped assistant names and purposes. See `app/core/agent_settings.py` and the Agents page. Use of the same directive in sessions and new agent jobs leaves project policy and tool limits enforced by the application. Jobs keep identity context across checkpoint recovery. Existing clients can still update tone and directives by omitting the new fields. The production build, 117 Python tests and all seven Chromium viewport checks passed. Nine opt-in tests were skipped. Eighteen targeted tests passed on SQLite 3.37.2. Browser checks verified saving and applying names on desktop and mobile. Discord and provider payloads used fixtures.

Schema 20 adds temperature and top-p overrides for the exact approved Gemini and Groq routes. See `app/providers/capabilities.py`, the adapter payload builders, `app/api/admin.py`, and Model Providers → Model sampling. The capability gate deliberately leaves other routes at provider defaults until qualified. No new environment variables or dependencies. The production build, 117 Python tests and all seven Chromium viewport checks passed. Nine opt-in tests were skipped. Six targeted tests passed on SQLite 3.37.2. Fixture verification covered request fields, fallback isolation, persistence and clearing to restore defaults. Live sampling requests were outside this test run.

The latest provider settings checkpoint adds documented model limits and capabilities in Model Providers → Configure. The opt-in `GET /v1/provider-setup?include_capabilities=true` projection reads exact endpoint/model profiles from `app/providers/capabilities.py`. The UI in `frontend/src/management.tsx` shows the active Atlas output cap from the routing overview. OpenRouter discovery adds validated catalog limits for eligible fixed free models. Its free router varies per request. The earlier browser fixture used an alternate hostname, which could not match the exact profile. It now uses the official hostname with the same offline mock transport. No migration, dependency or environment variable was added.

Validation passed with `npm run build --prefix frontend`, `.venv/bin/python -m pytest -q` (117 passed, nine opt-in live checks skipped), and `.venv/bin/python scripts/check_stitch_browser.py --screenshots /tmp/atlas-model-browser` at all seven viewport sizes. The focused chat and approval scripts passed at 390px and 1280px. Thirteen targeted tests passed on SQLite 3.37.2. Catalog values were verified against mock responses. Provider specifications can change independently of Atlas releases.

Next, show the selected route’s applicable input/context information and Atlas output cap in the conversation route picker. Reuse the profile registry and the conversation-scoped route API. Keep admin-only catalog and credential data scoped to provider settings, and keep routing and attachment policy enforced by the controller.

Atlas v0.9.3, SQLite schema 26, milestone 4 in progress. Branch `atlas-clawui` starts from `stitch-redesign` at `2862bd4`. The pushed tag `atlas-pre-clawui-2026-12-03` identifies the pre-migration checkpoint. Existing uncommitted work was preserved in the original checkout. Current changes are isolated in the ClawUI branch.

The ClawUI cutover uses vendored Lit templates, styles and icons in `frontend/src/clawui/`. `frontend/src/shell.tsx` owns the navigation drawer and creates a portal for Atlas’s React views. `frontend/src/api.ts` and `chat.tsx` keep browser cookies, CSRF, Atlas REST and durable SSE. `app/api/redesign.py` serves both current entry URLs, redirects the retired legacy route, and returns build instructions if assets are missing. Vite emits same-origin fonts to satisfy the existing content security policy. The full upstream notice is under `frontend/public/licenses/`.

Build with `npm ci --prefix frontend && npm run build --prefix frontend`. Run `.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 32` on a local machine. Deploy the complete `app/dashboard/next/` directory alongside FastAPI. Use existing database, installation key and deployment settings. No database migration or new environment variables were introduced.

Validation passed with 108 offline Python tests, the seven-width Chromium sweep, focused chat checks and approval checks at 1280/390. Nine opt-in hosted checks were skipped. Use the README commands for reruns. Browser console checks initially found a Vite-inlined font blocked by CSP, so Vite now emits fonts as files. Chromium offline emulation left an active SSE connection open, so the focused fixture now terminates the SSE response after its first text frame and verifies the browser’s real reconnect header. The hosted preview serves the new build locally on port 8765 with the same installation database. The external preview requires the environment owner’s login.

The previous milestone 4 slice adds GitHub enable/disable and a public connection test. The production build and 109 Python tests passed, nine opt-in provider tests were skipped, and a disposable controller returned HTTP 200 for the live GitHub public lookup. The seven-width Chromium sweep passed, including GitHub configuration at 390px and 1440px. The dashboard uses the existing installation tool policy and owner-only restriction API. `app/api/integrations.py` tests a fixed public repository through `app/tools/integrations.py`. The shared executor enforces installation, personal and project policy. No migration or credential was added. Browser controls are in `frontend/src/operations.tsx`.

The latest milestone 4 slice adds a SearXNG installation toggle and a connection test. The endpoint remains deployment-managed through `ATLAS_SEARCH_URL`. The Integrations view shares the existing tool policy API across SearXNG and GitHub. `app/api/integrations.py` runs a fixed probe through `app/tools/integrations.py`. No migration or dependency was added. The build, 110 Python tests, a loopback HTTP fixture and all seven Chromium viewports passed. Nine opt-in provider tests were skipped. SearXNG was tested with fixtures.

Next, add an inventory of effective tool availability and restriction reasons to Tools & Approvals. Reuse the existing scoped policy and server permission checks. Keep separate agent creation and configurable heartbeats out of the UI until those capabilities exist.

## Historical provider checkpoint

Discord browser administration is implemented. Schema 15 adds discord_integration. See app/core/discord_connection.py, app/api/integrations.py, app/interfaces/discord_bot.py and frontend/src/operations.tsx. The service starts without blocking FastAPI on an external gateway. A saved override can disable or replace the environment token. Reset clears the override. Existing notification jobs use the currently ready bot.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend, and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-discord-browser. The build and 108 offline tests passed, nine hosted checks were skipped, and Chromium passed all seven widths plus approval and legacy flows. The first sweep raced a project membership removal. Waiting for the successful API response fixed the test. Discord uses a fake gateway in fixtures. Next implement the GitHub connector controls for the existing public metadata tool.

## Previous milestone 3 checkpoint

Image-aware routing uses exact documented route capabilities in app/providers/capabilities.py. See app/api/runs.py, app/api/conversations.py and frontend/src/chat.tsx. Requests with images skip known text-only models and prefer known capable options. Missing capability data stays unknown. Pinned routes stay pinned. No schema change was required.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend, and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-image-browser. The build and 107 offline tests passed. Nine hosted checks were skipped. Chromium passed all seven widths and the approval and legacy workflows. The mobile fixture confirmed recovery with the same draft and image after switching away from a text-only model. Hosted images remain opt-in. Next implement browser management for Discord under milestone 4.

## Previous Groq checkpoint

Groq is opt-in through ATLAS_GROQ_FREE_PLAN. See app/config.py, app/providers/compatible.py, app/api/provider_setup.py and frontend/src/management.tsx. The adapter pins the official endpoint and llama-3.1-8b-instant. Use a dedicated Free Plan key. Existing credential storage, route selection, response streaming and rate-limit observations are reused. The model is text-only. No migration was needed.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-groq-browser. The build passed, 106 offline tests passed and nine hosted tests were skipped. Chromium passed all seven widths and legacy checks. The first approval run timed out waiting for the proposal row and both widths passed on retry. Mock tests cover the route lifecycle. Live inference remains opt-in. Next respect known model capabilities when routing image attachments.

## Previous Gemini checkpoint

Native Gemini Flash-Lite is opt-in through ATLAS_GEMINI_FREE_TIER. See app/providers/gemini.py, app/config.py, app/api/provider_setup.py, app/api/admin.py and frontend/src/management.tsx. Google does not report project billing tier in the model catalog. Use a dedicated key from a free-tier project. Native SSE uses the existing routing, cancellation and tool checks. Existing schema 14 is sufficient.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend, and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-gemini-browser. The build and 104 offline tests passed, nine hosted checks were skipped, and all seven browser widths plus the approval and legacy checks passed. The browser sweep logged a transient SQLite scheduler lock and completed. Mock gateway checks cover setup, streaming, fallback, discovery and credential removal. Live checks still require explicit opt-in. Next implement native Groq support with a pinned free model.

## Previous Ollama checkpoint

Native Ollama is available with ATLAS_OLLAMA_MODEL and optional ATLAS_OLLAMA_BASE_URL. See app/providers/ollama.py, app/api/provider_setup.py, app/api/admin.py, app/config.py and the Model Providers UI. Approval is literal loopback only and sends no credentials. Ollama must run with cloud disabled and the model installed. The controller rejects remote aliases reported by its catalog. Existing schema 14 is sufficient.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend, and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-ollama-browser. The build passed, 101 offline tests passed, and nine hosted tests were skipped. All seven browser widths plus approval and legacy checks passed. The legacy fixture logged a transient SQLite scheduler lock and completed. Tests use mock native HTTP and provider fallback. No real Ollama daemon or hosted provider was used. Continue with Gemini support under the free-only deployment boundary.

## Previous custom provider checkpoint

Deployment-approved custom OpenAI-compatible routes use ATLAS_CUSTOM_FREE_ROUTES. See app/config.py, app/providers/custom.py, app/api/provider_setup.py, app/api/admin.py and frontend/src/management.tsx. The dashboard manages a dedicated key for each fixed endpoint and model. Atlas filters model discovery to that approval and uses existing streaming and routing. Existing schema 14 is sufficient. Cloud preview only enables routes approved in the deployment environment.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend, and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-custom-browser. The build passed, 94 offline tests passed, and nine hosted tests were skipped. All seven browser widths plus approval and legacy checks passed. The browser fixture uses a mock gateway for setup, connection, streaming and credential removal. Next implement the local Ollama adapter within the same deployment trust boundary.

## Previous OpenRouter quota checkpoint

OpenRouter daily free quota is implemented on demand in Model Providers. See app/api/provider_setup.py and frontend/src/management.tsx. The API uses the current saved key at the pinned /key endpoint, rejects redirects and projects only validated request counters. The router and database schema 14 are unaffected.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend, and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-free-quota-browser. The build passed, 87 offline tests passed, and all seven browser widths plus approval and legacy flows passed. Nine hosted tests were skipped. Live checks still require explicit opt-in. The custom provider checkpoint above supersedes this next step.

## Previous rate-limit checkpoint

Provider rate-limit observations now appear in Model Providers. The router records the latest observed limit per enabled provider, including the model and Retry-After when it gives a positive wait. The admin endpoint reports the remaining wait and the existing Atlas cooldown. State is process-local and clears on configuration changes. Account quota reporting remains open. Files include app/providers/router.py, app/api/admin.py and frontend/src/management.tsx.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-rate-browser. The build and 82 offline tests passed, nine hosted checks were skipped, and all seven browser widths plus approval and legacy flows passed. The browser fixture simulates a streamed HTTP 429 at the end of the viewport sweep. Hosted checks still require explicit opt-in.

## Previous provider capability checkpoint

Model Providers now shows catalog-reported image input, tools and streaming in the Configure dialog. See app/api/provider_setup.py and frontend/src/management.tsx. Discovery uses the pinned endpoints, existing admin permissions and free-model validation. The optional query parameter preserves the plain model-list response. The existing schema stays at 14.

Run .venv/bin/python -m pytest -q, npm run build --prefix frontend and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-cap-browser. The hosted tests require explicit opt-in. The optional image test also needs a specific free vision model in ATLAS_LIVE_IMAGE_MODEL. The build passed, 81 offline tests passed, nine hosted tests were skipped, and all seven browser widths plus approval and legacy flows passed. Hosted capability and service performance remain unverified.

## Previous execution limits checkpoint

Scoped ceilings are implemented on stitch-redesign. Schema 14 adds execution_limits. See app/core/execution_limits.py, app/core/executor.py, app/api/agent_settings.py, app/api/writes.py, app/workers/queue.py and frontend/src/agents.tsx. Chat and agent jobs use the lowest applicable model-turn and tool-call ceilings. Lowering a ceiling can block additional work and a pending job write. Existing durable counters are included on resume.

The build passed, 81 offline tests passed, eight opt-in hosted checks were skipped, and all seven browser widths plus the desktop/mobile approval and legacy flows passed. Run .venv/bin/python -m pytest -q, npm run build --prefix frontend and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-budget-browser. The browser test initially found an ambiguous CSS locator after adding the limits panel. It now targets the original effective settings section. Next expose provider model capabilities and run the optional hosted streaming and image checks.

## Previous tool policy checkpoint

Tool restrictions are implemented on stitch-redesign. Schema 13 adds an empty deny table and preserves schema-12 preferences. See app/core/tool_policy.py, app/core/executor.py, app/api/agent_settings.py, app/api/writes.py and frontend/src/agents.tsx. Private runs use installation and personal policy; shared runs use installation and project policy. The same evaluator gates pending file approvals in the write transaction.

Verified the production build, 79 passing offline tests (eight hosted checks skipped), seven browser widths, and desktop/mobile approval and legacy workflows. The first browser run found delayed checkbox feedback. The panel now shows a pending state until it receives the saved policy. Run .venv/bin/python -m pytest -q and npm run build --prefix frontend, then python scripts/check_stitch_browser.py --screenshots /tmp/atlas-tool-browser. Next add scoped execution ceilings.

## Previous milestone 3 checkpoint

Agents implements tone and directives for installation, personal and project scopes. See app/core/agent_settings.py, app/api/agent_settings.py, migrations/012_agent_settings.sql and frontend/src/agents.tsx. Schema 12 adds an empty settings table to existing installations. Project requests exclude personal overrides. The shared Team conversation path injects effective settings per turn.

Validation used 76 passing offline tests, eight skipped optional live tests, all seven Stitch browser widths, the approval flow and the legacy desktop/mobile checks. The upgrade fixture initially inserted a five-column legacy conversation positionally; specifying named columns fixed the fixture. No dependency or environment variable was added. Next implement scoped tool restrictions that can narrow installation grants. Run .venv/bin/python -m pytest -q, npm run build --prefix frontend, and python scripts/check_stitch_browser.py --screenshots /tmp/atlas-stitch.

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

## Current state and next task

The latest UI revision places session actions in a single phone header and moves theme and refresh into the drawer. The old two-column navigation rule caused clipped labels on phones. The drawer now stacks its groups and has an explicit close button. The earlier fixed inspector consumed reading space even when the operator had no settings to change. Atlas serves its own static HTML, JavaScript, and CSS. The console reads controller health from `/health` and uses a toolbar inspector on desktop and mobile.

- Milestone 3 now includes routing policy, Memory, and Files. Offline verification reported 72 passed and eight hosted inference checks skipped. Chromium exercised at 1280px and 390px with a mock provider.
- Chat runs live in `app/api/runs.py`. Routing uses `app/providers/router.py`, `app/providers/compatible.py`, and `app/api/admin.py`. Memory and file operations use `app/api/memory.py`, `app/memory/store.py`, `app/api/workspace.py`, and `app/tools/workspace.py`.
- Hosted SSE, image capability, and load and retention on a 1 GB VPS remain unverified. The Files view supports flat UTF-8 text workspaces only. Existing free provider endpoints and credential scope remain enforced.
- HTTPS previews may terminate TLS before sending requests to Atlas. An earlier preview login failed because Atlas saw the upstream scheme as HTTP. For a reverse proxy, forward the canonical HTTPS scheme through trusted ingress and keep the browser origin and CSRF checks enabled.

**Recommended next task:** With explicit opt-in, qualify hosted text streaming and the configured free OpenRouter vision model. Continue milestone 4 with browser management for the existing GitHub metadata integration.

Run `python scripts/check_chat_browser.py` with Playwright, system Chromium, and the project virtual environment installed. It starts a disposable controller and mock provider.

The local app is usually served at `http://127.0.0.1:8000/dashboard/`. A v0.7-era installation uses its existing bearer via the **Bearer token** login option. For backups of installations with browser-managed credentials, retain the matching owner-readable encryption key next to the SQLite backup and protect it separately from Git.


## Stitch redesign checkpoint

The approved Stitch archive is still needed. The existing API audit, reference selection rules, and visual verification matrix are in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md). Resume by extracting the archive into `designs/`, mapping each reference folder to a screen, and then implementing the React migration. This checkpoint contains documentation only. Preserve any pre-existing console changes in the working tree separately.

## Stitch implementation checkpoint

The approved archive is extracted under `designs/`. The staged React console has locally built assets, an Atlas Precision shell, operator authentication, chat, an execution inspector, and appearance selection. It runs at `/dashboard/next/` after `npm ci --prefix frontend && npm run build --prefix frontend`. The existing dashboard remains available at `/dashboard/`. Continue with the mapped management screens and add screenshot and action verification for each. Run `python scripts/check_stitch_browser.py --screenshots /tmp/atlas-stitch` with the browser test prerequisites installed.


## Stitch management checkpoint

The React preview now includes Projects, Files, Providers, Agents, Memory, Approvals, Automations, Integrations, Team, Infrastructure, and Account pages in the shell. Project scope and selected thread travel through the React chat URL. Existing FastAPI authorization governs requests. The earlier standalone icon refresh is still separate working-tree work.

Known deviations from Stitch include partial account settings, an unavailable persistent agent configuration, no connector administration, no host telemetry, no project telemetry, and the supported text-only workspace file formats. The live preview is staged at `/dashboard/next/`. Before replacing `/dashboard/`, compare segmented settings and execution views more closely, finish legacy workflow parity, and verify setup and invitations end to end.


## Project access and runtime records checkpoint

The staged Stitch console uses the published Cloud HTTP port 8765 at `/dashboard/next/`. Run `npm ci --prefix frontend && npm run build --prefix frontend` before serving the assets from FastAPI. The older dashboard remains at `/dashboard/`.

Projects now exposes the existing administrator membership APIs. Team displays member IDs used to grant access. The browser test verifies a separate signed-in member gains and loses project visibility. Infrastructure now reads request and job records from the existing administrative endpoints and supports pagination and refresh. These changes require no database migration or new backend API.

Next, review the account and approval layouts against their Stitch remakes with real test data, then assess legacy workflow parity before switching the default route.


## Stitch approvals and account checkpoint

The staged console offers run-scoped workspace approvals with original and proposed content, confirmation, and a link back to the originating conversation. Account uses the Stitch two-pane layout for the identity, available appearance controls, and sign-out. Infrastructure shows the owner-only audit trail. Team can issue one-time bearer credentials for an administrator-created member, and new projects can carry an optional Discord channel ID.

Before making the staged console the default, port and verify the legacy stored-attachment picker, custom free OpenRouter model entry, and job activity inside chat. Keep the legacy console available at `/dashboard/` until then. Run `python scripts/check_stitch_approvals.py --screenshots /tmp/atlas-approval-preview` with the built frontend to exercise real file-change approvals using mock inference.


## Chat parity and preview recovery checkpoint

The Stitch chat now supports reuse of saved conversation attachments, custom eligible OpenRouter model IDs, and owner-scoped job activity in the execution inspector. The 503 after reapplying the HTTP preview port occurred while no Atlas process was listening on 8765. The controller was restarted on that port and the current HTML and bundled assets were verified locally. Reapplying Cloud environment settings can stop preview processes. Check the configured portal and local health before sharing the link.

Next, run the remaining cutover review before promoting `/dashboard/next/` to the default dashboard.


### Recurring Cloud preview 503

The Cloud preview portal may remain registered after a runtime reboot. A 503 with no local listener on port 8765 requires restarting the FastAPI controller on that port. The latest incident confirmed a fresh runtime boot with no listener, followed by successful local health, dashboard, JavaScript, and stylesheet checks after relaunch. The anonymous HTTPS preview response was the expected gateway sign-in challenge.

Use the existing trusted HTTPS ingress configuration and a detached process for previews. Detaching keeps the process independent of the interactive shell. A full Cloud runtime reboot still requires restarting the controller. Leave the existing installation database and credentials in place.

## Conversation navigation checkpoint

v0.9.4 redesign work remains staged at /dashboard/next/. Conversation history now pages through older threads, keeps scope browsing separate from the open chat, and uses a desktop sidebar or phone dialog. Cold links retain the thread, project or approval context. Chat uses its existing code renderer for streamed and saved replies. The legacy drawer previously intercepted Escape while a dialog was open.

Build with npm run build --prefix frontend. Run python scripts/check_stitch_browser.py, python scripts/check_stitch_approvals.py, python scripts/check_chat_browser.py and .venv/bin/python -m pytest -q. All seven Stitch widths and both approval and legacy widths passed. Python reported 72 passed and eight optional live checks skipped. Next restore the seven-day request activity from admin/overview on Infrastructure, then verify the default-route deployment on a clean checkout. In the hosted preview incident a uniquely tagged health request reached Atlas and returned 200 while the signed-in portal displayed 503.

The request-activity parity item is complete. Infrastructure consumes the existing admin overview and exposes daily counts in an expandable table. Next qualify the default route with built and source-only checkouts.
