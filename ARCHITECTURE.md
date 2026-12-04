# Atlas web control panel architecture

## Product contract

An administrator installs Atlas, opens its web address, claims the installation, configures and tests a provider, and invites a teammate. The teammate accepts the invitation and starts a persistent private or project conversation. The same application handles settings, approvals, automation and recovery. ChatGPT and OpenClaw inform the interaction design. Atlas retains its own permission model, low-resource controller and optional messaging clients.

This is the target architecture. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for current capabilities and [ROADMAP.md](ROADMAP.md) for delivery order.

## Implementation as of v0.9.3

- Python 3.12+, FastAPI, Uvicorn, Pydantic and a shared asynchronous HTTPX connection pool serve API and same-origin HTML/CSS/JavaScript. The existing console is served directly from `app/dashboard/`. React, TypeScript, Vite and Tailwind remain the preferred stack for the expanded static client.
- `app/database/store.py` applies numbered SQL migrations transactionally using aiosqlite and SQLite WAL. Schema 8 adds `conversations` and a nullable foreign key on `session_turns`. Null links preserve default histories used by existing API and Discord clients. Named threads use the same scoped context service, with 15 recent turns per inference and a cursor for older history in the browser.
- `app/core/web_identity.py` and `app/api/browser.py` protect the owner claim, issue revocable browser sessions and handle expiring invites. Provider settings use Fernet encryption, with a separate owner-readable installation key. HTTPS is required for non-loopback browser mutations.
- `app/core/team.py` resolves membership and guards turn insertion after inference. Named project conversations are readable by project members and writable by members with write roles. The creator with write access controls the lifecycle. Transcript deletion cascades through chat turns and leaves independent memory and execution records in their own lifecycles.
- `app/providers/compatible.py` and `app/providers/router.py` handle compatible requests, retries, cooldowns and free-route fallback. `app/core/executor.py` bounds tool execution and reuses prior outcomes in a run. SQLite FTS5 backs scoped memory. APScheduler triggers durable SQLite jobs, with an optional authenticated worker protocol.
- The controller runs as one process under systemd or Uvicorn. Discord is optional. Telegram remains pending.

Schema 9 adds run and event records, optional per-thread routing preferences and bounded attachment blobs. SQLite stores each streamed delta with an ordered event ID. A transactional write links a completed run to its transcript turn and persists any extracted memory. Restart marks unfinished runs interrupted. Edit and regenerate reference a source turn and use the transcript before that turn as context. Each result is appended as a separate turn.

The controller reads upstream SSE through HTTPX and uses the existing tool dispatcher for streamed tool calls. A provider attempt boundary clears partial browser output before fallback. The browser subscribes through the same-origin run SSE endpoint and reconnects with an event cursor. Subscription reads recheck session and conversation access. Job event activity uses an authenticated polling cursor, and approval decisions use the existing reviewed-write paths. One controller owns the active run tasks. Stop cancels the sender's task and closes its provider request.

Attachments use same-origin authorized downloads with an attachment disposition. Text is forwarded up to the model input limits. Eligible images are forwarded as provider image parts when explicitly selected for a send. Rendering uses React Markdown with GFM tables and syntax highlighting. Raw HTML is skipped, remote image embeds render as text, and generated code highlighting uses escaped token markup.

Schema 10 persists provider attempt timeout, retry count, and cooldown. Completed chat and streamed runs share routing policy. An interrupted stream that produced text can advance to fallback without retrying the same partial output. Schema 11 maintains the memory FTS index after text edits. Memory imports use a single SQLite transaction and reapply current scope permissions for each note.

The browser serves a static chat-first shell under `/dashboard/`. Its health indicator reads `/health`. The toolbar opens an on-demand inspector on desktop and mobile. The inspector holds scope, route and attachment controls, and job activity. The Files API reuses the descriptor-based personal and project workspaces. Writes compare the submitted original content and serialize with approval-backed writes.

## Deployment and ownership of state

| Component | Responsibility |
| --- | --- |
| Browser | Responsive chat and control views, dark and light themes, collapsible sidebar, accessible dialogs and status feedback. Build the preferred React/TypeScript client with Vite and Tailwind into versioned static assets. |
| FastAPI controller | Serve the assets and same-origin API. Authenticate requests, authorize objects, validate settings, dispatch bounded agent runs, schedule jobs and publish scoped events. Keep one shared HTTP pool and one scheduler per controller. |
| SQLite and scoped storage | Use WAL, versioned migrations and transactions for identities, durable configuration, conversation/message IDs, runs, memories, approvals, schedules, usage and audit events. Store bounded attachment bytes in private storage and record ownership, type and size in SQLite. |
| Provider and integration adapters | Resolve credentials on the server, normalize requests and streamed events, report capabilities, health and limits. Web, Discord and Telegram share application services. |
| Worker | Claim typed jobs over the authenticated internal API. Isolate expensive file processing and browser automation here. Keep credentials and access scoped to the job. |

Production serves prebuilt assets without a Node.js server. Paginate lists and logs, cap upload and stream buffers, and limit concurrent runs. Measure the controller during chat, job processing and backup on a roughly 1 GB Ubuntu VPS. The current deployment runbook remains in the [README](README.md).

## Setup, identity and administration

The installed controller must start in a setup state with no AI credential. The installer supplies a single-use owner claim or equivalent proof of installation ownership. Claiming the owner and closing setup must be atomic. Existing installations retain their owner and data. Opening an unclaimed instance to the network must never allow an arbitrary visitor to become owner.

Provide secure login/logout, expiring invites, account management, scoped API token issuance, rotation and revocation, roles, project membership, user and team usage limits, and security/audit logs. Browser sessions should use revocable secure HttpOnly cookies over HTTPS, with SameSite policy, origin checks and CSRF validation on mutations. Preserve bearer authentication for existing API clients. Enforce authorization at the route and data-query boundaries, including downloads, streaming subscriptions, exports, restores and service controls.

Persist operational settings securely. Validate changes against a versioned schema, apply them consistently to runtime state, and audit the actor, affected scope and outcome. Keep the encryption root under the service account outside the database and outside exported configuration. Encrypt stored provider and integration credentials using authenticated encryption. The browser submits a new secret over TLS and subsequently sees only a masked identifier, configured state and rotation controls. Provision distinct keys for this installation's NVIDIA and OpenRouter accounts only on their approved free routes. A custom endpoint gets its own credential and must never inherit those keys or bypass the installation's free-only policy.

## Conversations and events

Give each conversation an ID, title, owner or project, archive state and provider/model preference. Support creation, rename, scoped search, archive and confirmed deletion. Migrate existing session history without mixing private users or projects. Store individual messages and generation attempts so editing and resending a message, or regenerating a response, has a defined history. Preserve prior approvals and tool execution records when retrying. Stop generation on the server and persist the resulting run state.

Stream actual provider output, tool execution status, approval requests and terminal outcomes via the run SSE contract. It uses run IDs, ordered event IDs and an authenticated reconnect cursor. Job activity uses a separate cursor endpoint. Deduplicate replayed events and surface interruption explicitly. Once text has been delivered, a fallback attempt must identify a new attempt so output from two models cannot silently merge. Bound event retention and honor cancellation and revoked membership.

Support file and image attachments, capability-aware routing to compatible models, sanitized Markdown, syntax highlighting and copy buttons. Validate size and content type, restrict active content and enforce conversation access on every read. Keep scoped conversation history distinct from selectively retained memory.

## Provider and agent settings

Schema 14 adds the execution_limits table. The effective model-turn and tool-call ceilings are the lowest among the controller ceiling, installation policy, and the applicable personal or project policy. GET /v1/agent-settings reports the saved overrides and effective limits for chat and agent jobs. PUT /v1/agent-settings/limits uses the existing audited scope permissions.

The executor checks current limits before model rounds, before accepting tool batches, and before dispatching reserved calls. Durable jobs include consumed turns and reserved calls from SQLite when resuming. Approving a pending job write also checks those counters within the file approval transaction. A limit change takes effect at the next check. Model turns count executor rounds, including a round that uses provider fallback.

Schema 13 adds tool_restrictions, indexed separately for installation, user and project. Each row denies one grant. Private requests combine installation and personal denials. Shared requests combine installation and project denials. Server grants, role and integration availability still bound both. GET /v1/agent-settings reports blocking sources per permission. PUT /v1/agent-settings/tools/{permission} changes one restriction with the existing scope authorization, write transaction and audit.

Interactive chat, session runs and background agent jobs use the same executor checks before advertising tools, before dispatch (including cached or journaled calls), and before forwarding tool results. File approval checks the current policy within the transaction that publishes the file. Changes govern subsequent checks; actions already completed cannot be recalled.

Schema 12 adds an optional preference row per installation, user or project. The server resolves tone and instructions independently. Personal chats inherit installation values and apply user overrides. Project chats inherit installation values and apply project overrides. Unset tone and directives contribute no custom behavior. The assistant directive precedes recalled notes and history in provider-bound scoped chat. The stateless endpoint keeps its caller-supplied messages.

GET and PUT /v1/agent-settings take scope and, for project settings, project_id. Writes require confirmation. Only the owner edits installation defaults. Personal edits require a writable account. Project edits require membership and either the owner role or the creating administrator. The write transaction checks membership and role and audits the scope identifier. Audit rows exclude preference text.

Admins can add, edit, remove, enable and disable bundled or arbitrary custom OpenAI-compatible providers. Configure API keys, base URLs, model IDs, default models, priority, fallback chains, retries, timeouts and cooldowns. Provide explicit connection tests, model discovery where supported, capability and rate-limit indicators, and manual model entry where discovery is unavailable. Authorize outbound destinations and keep credentials bound to the intended endpoint, including discovery and tests. Route selection must reconcile conversation preferences with provider availability, model capabilities, cost policy and permission.

Expose agent name, personality, system prompt, autonomy level, tool grants, execution limits, context-window strategy, memory behavior, heartbeat and background-task settings. Show the effective value and where it came from. Apply installation defaults, project policy and user preferences where appropriate. Narrower scopes may customize presentation and behavior within the enclosing safety, resource and permission limits. Check limits before and during execution.

## Other operational surfaces

| Surface | Required browser operations and backend effects |
| --- | --- |
| Memory and workspace | Browse, search, add, edit, delete, import and export personal, team and project memories. Provide a scoped explorer for upload, download, creation, editing and confirmed deletion. Reuse membership queries and approval-bound writes. Validate imports before committing and preserve ownership on export. |
| Integrations | Configure Discord and Telegram bots, GitHub, MCP servers and external APIs. Manage credentials, connection tests, enablement and connection status live. Differentiate configured, connected, degraded and disabled states using observed evidence. |
| Tools and skills | List capabilities and their input schemas, enable or disable tools and skills, configure permissions and approval requirements, and inspect execution history. Support administrator-authorized custom tools via a registered, validated capability contract with isolated execution. Preserve explicit approval for sensitive writes and administrative or destructive actions. |
| Automation | Create, edit, pause, resume and delete schedules. Support cron expressions, timezones, recurring heartbeats and notification channels. Monitor progress, cancel or retry jobs, review approvals, and inspect durable history and results. Show upcoming runs and specify behavior around DST, downtime and missed runs. Retry using existing execution records so completed side effects are not blindly repeated. |
| System management | Show CPU, memory, disk, uptime, provider health, worker heartbeats and live application logs with server-side secret redaction. Attribute token usage and estimated API costs to known models and pricing. Indicate unknown usage or prices explicitly. Provide configuration import/export, consistent database backup and restoration, and narrowly authorized service-management operations. |

For restoration, verify schema compatibility, encryption-key availability and attachment/workspace dependencies. Preview the change, require owner authorization and explicit confirmation, take a recovery copy, quiesce writers and verify integrity before switching back to service. Delegate service operations to a bounded supervisor interface. Do not expose a general shell through the panel.


## Web console

The browser client lives in `frontend/`. Atlas adapts ClawUI’s Lit shell, icons, theme resolver and layout styles under `frontend/src/clawui/`. `Shell` mounts the Atlas React views into the Lit content region via a portal. The shell handles grouped navigation, keyboard focus, collapse and responsive drawers. React owns session state, conversation rendering, dialogs and settings. Vite emits locally built CSS, JavaScript, fonts and the licence notice into `app/dashboard/next/`. Secondary screens load code on demand.

FastAPI serves the same entry point at `/dashboard/` and `/dashboard/next/`, with hashed same-origin assets and a restrictive content security policy. The retired `/dashboard/legacy/` URL redirects to the main entry point. Hash navigation preserves deep links for conversations, project scopes and approval requests. Missing build assets return HTTP 503 with instructions.

The frontend adapter uses Atlas's existing session cookie, origin checks, CSRF header and `/v1` HTTP APIs. Chat consumes durable run updates via same-origin Server-Sent Events. The browser reconnects with `Last-Event-ID`; reloading recreates the stream and replays the run. Server-side authentication and scope checks cover every page of the stream and all mutations. Discord connects only if configured as an Atlas integration. The web console requires no gateway service or WebSocket client. No SQLite migration is needed for the cutover.

Chat selection now lives in the hash route. Project, thread and approval parameters survive browser reload. The history panel keeps its search scope separate from the displayed transcript and pages the authorized conversations endpoint in groups of 50.

## Provider routing and observability

The owner/admin provider setup list accepts `include_capabilities=true` and returns documented profiles keyed by the exact provider, endpoint and configured model. The dashboard shows model specifications alongside the active Atlas output cap from the existing routing overview. OpenRouter's automatic free route varies by selected model. On-demand model discovery exposes normalized image input, tool calling and streaming fields, plus available positive token limits from the OpenRouter catalog for eligible fixed free IDs. Missing or malformed metadata stays unknown. Both projections are advisory. Routing, tool grants, attachment validation and token budgets continue to use their existing enforcement paths.

The router keeps the latest rate-limit observation per enabled provider in memory. The admin-only /v1/admin/provider-limits endpoint projects the model, observation time, remaining positive Retry-After delay and current provider-wide Atlas cooldown. Provider reconfiguration resets the observation and prevents earlier attempts from repopulating it. The endpoint makes no upstream calls and stores no response bodies or arbitrary headers.

The owner/admin OpenRouter quota endpoint reads the documented /key endpoint on demand at the pinned official origin. It refuses redirects, bounds response size and time, and returns only validated daily free-request counters. This does not issue inference or change routing. [OpenRouter key metadata](https://openrouter.ai/docs/api-reference/api-keys/get-current-key)

Custom OpenAI-compatible routes require a deployment-approved exact endpoint/model pair in ATLAS_CUSTOM_FREE_ROUTES. Atlas requires HTTPS except for literal loopback HTTP. The operator approves only trusted destinations and free models. Browser administrators can configure credentials and activate approved routes. Custom ciphertext binds the route ID, endpoint and model, and custom requests use a separate HTTP client with environment proxies and redirects disabled. Removing an approval stops loading the route. Existing bundled provider storage stays compatible.

Native Ollama is an opt-in, credential-free loopback adapter. The controller requires the approved model to be installed and checks the native model catalog for remote aliases before inference. A direct HTTP client with proxy inheritance and redirects disabled carries native NDJSON, tool-call and inline image messages. Atlas uses the existing router, replay stream, tool authorization and job limits. Dashboard enablement uses existing storage.

Native Gemini is available when the deployment opts in with ATLAS_GEMINI_FREE_TIER. The adapter pins the Google Gemini API origin and gemini-2.5-flash-lite. The encrypted credential is bound to this route and is sent only in the Google key header. The operator supplies a key from a free-tier project because the Gemini model metadata does not disclose project billing. Atlas translates native SSE, tool calls and inline images through the existing executor. [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)

Groq uses the existing OpenAI-compatible streaming adapter and the documented max_completion_tokens request field. Deployment opt-in pins the official endpoint and llama-3.1-8b-instant. The key uses the existing encrypted endpoint binding. The platform operator supplies a Free Plan key because model discovery does not identify the billing plan. [Groq API](https://console.groq.com/docs/api-reference)

Image routing uses an exact provider/model capability table. Automatic routes omit known text-only models and try known image-capable routes before unknown routes. Admin routing order is preserved within each group. A pinned eligible route stays pinned. Attachment authorization precedes the check, and the run rechecks routing before inference. The optional conversation route projection exposes only documented capability values. [OpenRouter free router](https://openrouter.ai/openrouter/free) · [Groq model](https://console.groq.com/docs/model/llama-3.1-8b-instant) · [Gemini models](https://ai.google.dev/gemini-api/docs/models)

## Integration configuration

Schema 15 adds a singleton encrypted Discord configuration. A browser override can disable an environment-configured bot, retain or replace its token, or restore the deployment state. The optional Discord task starts independently of FastAPI. A failed login or missing optional library leaves the controller available. Admin-only integration endpoints show sanitized health and audit changes. Jobs use the current active connection.


GitHub metadata shares the existing `github.read` permission. The Integrations page reads the installation tool policy and uses the owner-only restriction API. The executor checks effective policy when advertising tools and dispatching calls. The owner/admin connection test performs a bounded anonymous lookup of `github/docs` on the pinned public GitHub API and returns a status without repository details. There are no new credentials or schema changes.

SearXNG uses the same installation policy controls for `web.search`. The controller reads the search endpoint from `ATLAS_SEARCH_URL`. An owner or administrator can run a bounded search with a fixed query through the existing adapter. Rate limits and malformed or failed upstream responses produce sanitized errors. The browser receives the outcome and never receives the endpoint or search results from the check. The integration reuses the current schema and deployment configuration.

Schema 16 replaces the run timestamp default with integer `strftime` for SQLite 3.37 compatibility. It rebuilds run and event tables in one transaction with foreign keys enabled, preserving event IDs and recreating run indexes and approval triggers. Startup verifies the Python SQLite library supports SQL RETURNING, JSON and FTS5 through a version check and feature probes.

The managed deployment prepares versioned releases and snapshots a stopped controller’s state before starting a release that may migrate it. Backups include the installation key and are root-only. Discord connection diagnostics use fixed messages and log codes. Gateway reconnects use a bounded retry loop for transient failures, and the dashboard refreshes while a connection attempt is active.

Schema 17 stores Discord message mode with the existing integration settings. Slash mode is the upgrade default. The Discord adapter subscribes to DM messages and linked-channel mention events only when selected, without using the privileged Message Content intent. The existing Discord mapping and project checks guard inference. Guild replies go by DM and Atlas revalidates mapping, channel binding and membership before each reply chunk. The controller keeps a bounded in-process event cache and limits natural-message inference to four active users, with at most one request per user. Ordinary messages use text and shared Atlas conversation history. Tool requests and job submission stay on slash commands.

Schema 18 adds verification challenges, with one hashed code and expiry per Atlas user. Issuance and revocation use the authenticated Atlas API. The DM-only slash command redeems a challenge with the authenticated Discord sender ID. Atlas binds the unique Discord ID and consumes the code in a single audited write transaction. Administrative revocation follows the owner/admin role boundary. Discord reply and notification delivery recheck the current identity mapping.

Atlas’s chat surface shares a single reading width between the transcript and composer. The application groups thread controls in one heading row and shows stream, error and archive states on the same surface. Appearance lives in Account settings. The desktop rail and mobile drawer share workspace navigation, and the drawer backdrop renders only while the drawer is open.

Schema 19 adds names and purposes to the scoped assistant settings. Each field resolves independently with project or personal overrides above installation defaults. Shared projects exclude personal preferences. The conversation service and new agent jobs share one directive builder. Jobs with a checkpoint reuse the saved context. The browser reads the effective display name through an authenticated endpoint that returns the name alone. Tool grants, execution limits and project membership continue to be enforced in the application.

Atlas builds `IDENTITY.md` from the effective name and purpose and `SOUL.md` from the effective tone and Markdown directives. The same renderers generate the scoped download responses and system context. The documents live in the existing settings store and are isolated from mutable workspace files and tool output. For standalone identity questions, scoped sessions, browser runs, Discord and new agent jobs answer locally as `atlas/identity`. Browser runs persist the reply through the normal text event and transcript path without a provider attempt. Model-specific questions, compound prompts and messages with attachments still use the provider. Existing transcripts are preserved.

Schema 20 stores optional temperature and top-p overrides for exact provider endpoint and model combinations. The admin API checks the active model and the capability list before saving. Configuration applies under the routing lock. The Gemini and compatible adapters recheck capability when building the wire payload, and each fallback uses only its own values. Unset fields are omitted and a reset restores provider defaults.

Schema 21 adds installation `agent_documents` and run-scoped `chat_artifacts`. Agent Documents uses owner-only routes and audited mutations, with a fixed protected registry. Installation IDENTITY.md and SOUL.md project the existing settings. AGENTS.md, TOOLS.md, USER.md and MEMORY.md have bundled defaults and database overrides. Active custom Markdown and the four policy documents join scoped system context. Private memory continues through its existing retrieval path. Browser uploads stay scoped to conversations and are available from a new chat.

The `create_chat_file` tool is available only in browser runs with tools enabled and the effective `files.propose` grant. It creates bounded downloads in memory, without touching the workspace. Atlas checks the grant in the transaction that saves the reply, generated files and completion status. Downloads recheck run and project access and serve as same-origin attachments. Deleting a named conversation removes its generated files through foreign-key cascades. Word documents use the standard OOXML container with escaped text, and generated CSV files neutralize formula-like cells.

Schema 22 stores new conversation uploads of up to 50 MB in bounded SQLite chunks. Uploads are validated incrementally into a temporary file. The controller copies chunks in the authorized attachment transaction and reads them in order for downloads, rechecking scope during streaming. Existing attachment blobs retain their metadata and remain readable. Text above 1 MiB is reduced to a UTF-8-safe 64 KiB prefix for inference. Images exceeding the 1 MiB model input limit can be saved and downloaded. The browser displays the applicable limit before sending.

The dashboard groups assistant behavior and documents under Assistant. Memory sits with Workspace. Workflows contains Automations and Approvals. The existing routes are retained. Assistant Settings separates identity and reply style from tool restrictions and execution limits.

### Automatic memory and context

Schema 23 adds per-user extraction preferences and separate source, category, review, activity and expiry metadata for auto-captured memories. Capture runs inside the completed turn transaction. It evaluates bounded user text with conservative local rules, deduplicates within owner and scope, and recognizes named updates. Shared runs can capture project statements and do not recall personal notes. FTS5 ranks relevant eligible notes with small recency and importance adjustments. Expired entries are hidden from inference and pruned by a small scheduled batch.

The shared context builder combines agent documents, scoped retrieval, recent turns and an extractive digest under the configured budget, clamped to known route limits. Evidence appears as untrusted user context. Recent turns stay paired, and resumed tool jobs retain their existing checkpoint. Compaction derives from the existing recent history window and leaves the transcript intact. This checkpoint does not introduce provider-assisted summarization, exact token accounting or a vector index.

Schema 24 adds streamed artifact parts beside the legacy blob column. A run stages its files on disk under a configurable budget and only publishes completed files when the transcript commits. The installation-wide quota is checked in that transaction. The same download route keeps authorizing each chunk. Output can be assembled in UTF-8 sections, copied from authorized inputs, or ZIP-packaged. Optional rich rendering and image preparation load libraries only when needed. Original attachments remain immutable.

Text attachment tools enforce conversation membership, scope and file grants. They expose bounded byte ranges and paged scans with precise offsets. Tool data is untrusted and remains separate from privileged system context. Large images are optionally decoded in one bounded slot and sent as a JPEG derivative.

Schema 25 adds protected document-text indexes and a persistent pending-memory queue. Attachments and generated artifacts retain SQLite chunk storage to keep authorization, foreign-key cleanup and publication transactional. Temporary originals used for extraction are anonymous files. Handled archives are validated before decompression; extracted sections carry source locations and bounded text. PDF parsing runs as a subprocess with separate wall-time, CPU and address-space limits. No parser executes uploaded Office macros, spreadsheet formulas or document scripts. SQLite FTS5 can select a few authorized sections for tools-enabled chat and new agent jobs. Indexed text is untrusted and context assembly treats it as ordinary evidence.

Automatic capture batches eligible turn IDs in the transaction that saves completed turns. Processing is resumed by the next eligible turn after restart. At capture time it rechecks project membership for every pending source.

Schema 26 adds one rolling summary per named conversation, keyed by its conversation ID with cascade deletion. Before inference, the context service examines up to 48 unsummarized turns older than the recent window and selects bounded extractive entries with source turn IDs. The persisted digest advances in the same transaction as a completed reply. SQLite access checks keep project summaries within member-visible conversations, and raw tool inputs and outputs are excluded. A revision can reuse a checkpoint only if its watermark predates the recent context window; otherwise it calculates a bounded, read-only digest of eligible earlier rows. Model context receives only the highest-scoring excerpts that fit the budget, marked as untrusted. Default unnamed histories and saved background-job execution checkpoints use their existing context paths.
