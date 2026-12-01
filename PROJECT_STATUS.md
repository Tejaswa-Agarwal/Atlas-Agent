# Atlas project status

The 1 December 2026 release is v0.8.1 with SQLite schema 8. The named-conversation slice of milestone 2 is available alongside the v0.8.0 setup flow. [Roadmap](ROADMAP.md)

| Area | Implemented baseline | Gap to the amended requirements |
| --- | --- | --- |
| Web application | FastAPI serves the responsive static client. Fresh installations support a protected owner claim, expiring sessions and single-use invitations. Existing bearers also work for browser login. | Themes, collapsible sidebar, real-time subscriptions and password recovery. |
| Chat | Private and project chats use the existing scoped session service. Members can create named conversations, search by name, page through history, rename, archive, restore and delete. Existing API and Discord conversations retain their default history. | Streaming, edit/stop/regenerate, attachments, rich rendering and inline events. |
| Providers | Start without keys. Operators can configure, rotate, discover, test and enable free routes in the browser. Encrypted credentials, ordering and output limits persist. Endpoints are pinned to the two supported providers. | Custom compatible endpoints, additional adapters, per-conversation selection and broader routing controls. |
| Agent, tools and skills | Bounded async executor, tool registry, server grants, request replay handling, scoped files, human-reviewed writes, GitHub metadata, optional search and fixed Linux diagnostics. | Editable agent behavior, scoped settings, tool/skill policy and history screens, authorized custom capabilities. |
| Memory and files | SQLite FTS5, scoped selective recall, memory save/search/forget APIs, private/project workspaces, reviewed file creation and edits. | Browser memory management, editing and portability, file explorer, uploads/downloads, attachment handling and confirmed deletion. |
| Integrations | Optional Discord bot, public GitHub repository metadata and configurable SearXNG integration. | Browser connector management and operational status, Telegram, MCP servers and external API integrations. |
| Jobs and automation | SQLite queue, interval schedules, cancellation, recovery, review waits and optional Discord notifications. A separate authenticated worker can process text statistics. The console shows job metadata. | Browser scheduling, cron/timezones, heartbeat, notification settings, result inspection, cancellation/retry and approval decisions. Worker liveness requires actual heartbeat telemetry. |
| Administration | Owner/admin/member/viewer roles, user provisioning, project membership, hashed member tokens, owner audit, team and project controls. | Full account/token lifecycle, usage limits and consolidated security/approval management. |
| Operations | Health endpoint, seven-day interactive request metrics, request outcomes and durations, cooldown state and uptime. | Resource telemetry, live redacted logs, token/cost accounting, configuration portability, backup/restore and service controls. |

## Verification baseline

At the v0.7 release, 61 tests passed including opt-in free-provider checks. Chrome checks exercised login, member creation and role changes, project membership, provider order, job and audit views, mobile layout and logout on a temporary database. The local service returned healthy after restart. These are historical release results.

A separate worker process was exercised over loopback. Live Discord delivery, live SearXNG search, deployment on a separate worker VPS and sustained performance on a 1 GB VPS still need deployment evidence. Existing startup and recovery instructions are in the [README](README.md). For a fresh installation, the installer supplies the private claim code. Remote browser access requires HTTPS. Restoring browser-managed credentials requires both the database and its installation key.


Chrome exercised desktop owner claim, saving and testing a free NVIDIA route, issuing an invitation, mobile member acceptance, keyboard submission, live chat, reload, sign-out, invalid-login feedback and sign-in. A controller started on the existing installation, returned healthy, accepted the original owner bearer and reported both enabled free routes.

The offline suite passed 58 tests, including a schema 6 upgrade with a pre-existing member credential, private history and routing preference. Six opt-in tests were skipped in that run. An earlier full run passed all 63 then-existing tests with live inference enabled, including independent NVIDIA and OpenRouter checks. The final browser authentication and migration test module also passed separately.


## v0.8.1 verification and known gaps

- Offline suite reported **62 passed and 6 live checks skipped**. Coverage includes private isolation, project membership and revocation, creator-only changes, pagination, restart persistence, transcript deletion and archiving during inference.
- Chrome exercised desktop and mobile named conversations, keyboard submission, a live free NVIDIA reply, reload and sign-in, title search, archive, older-message pagination and deletion on a temporary database. The local controller restarted on the existing installation, reported v0.8.1 and healthy status, required authentication and accepted the existing owner bearer.
- Full live-provider suite evidence is from v0.8.0. Provider inventory, eligibility and rate limits can change. Starlette's TestClient HTTPX deprecation and Discord's Python `audioop` deprecation appeared in the test output.
- Chat still returns a completed reply. Durable runs, reconnect, stop, edit and regenerate, Markdown/code controls, attachments, per-conversation model selection and live events remain open. The target low-memory VPS and remote worker still need release qualification.
