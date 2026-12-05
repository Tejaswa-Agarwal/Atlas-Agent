# Atlas development roadmap

The original seven milestones delivered the v0.7 foundation and administrative console. The following milestones extend that running system. Web setup, member chat and provider management are the first implementation milestone after the foundation. Each subsequent milestone ships its backend and browser controls together.

## 1. First-run setup, authentication, basic chat and providers

Shipped in v0.8.0. See the [verification record](PROJECT_STATUS.md).

- Start a fresh controller without provider credentials. Add a protected browser-based owner claim, secure login/logout, invitation acceptance and a role-aware web entry point. Preserve existing tokens and the owner/admin console.
- Deliver a responsive chat shell with persistent private and authorized project history. Add basic provider management with encrypted key entry, base URL, an automatically populated model selector, manual entry for eligible routes, connectivity testing, enablement and persisted routing. Keep existing keys restricted to their approved free models.
- **Acceptance:** On a clean installation, an owner uses only the browser to finish setup, configure a working provider and invite a member. That member logs in, sends a message and finds the reply after reload. A second user cannot read the conversation. A second owner claim fails. An upgraded v0.7 installation retains users, histories, settings and working API clients.

## 2. Complete the conversation experience

Member chat supports message-level provider selection within approved routes and a searchable live model browser for enabled providers. Deployment pins and managed-agent chains constrain which models are selectable. v0.9.0 implements durable runs over provider token streams, scoped SSE replay, Stop, edit and resend, regenerate, named conversation management, title and transcript search, free-route selection, attachments, Markdown/code controls and responsive navigation with light and dark themes. Tool and approval updates are visible in run activity. Job updates are available in the conversation view.

Offline tests cover shared project visibility, revocation, replay, cancellation, restart and provider fallback after partial output. Desktop and mobile browser results and remaining qualification are recorded in [PROJECT_STATUS.md](PROJECT_STATUS.md).

The chat and shared dashboard shell now use a quieter palette, a single thread heading, and a consistent composer. Remaining qualification includes hosted provider SSE and image support, and event retention and load measurements on the target VPS.

## 3. Runtime settings, provider lifecycle, memory and workspace

In progress. v0.9.2 refines the chat-first console with keyboard navigation and an on-demand inspector. v0.9.1 delivered the initial console and the initial provider, Memory, and Files workflows.

- The Providers dashboard now supports free-route order, per-route output limits, persisted attempt timeout, retry count and cooldown. It shows route availability and active cooldowns. The provider view reports observed rate limits and retry waits. OpenRouter daily free-model account quota is available on demand. Deployment-approved OpenAI-compatible endpoints can now be managed and selected from the dashboard. Native loopback Ollama support is implemented. Native Gemini Flash-Lite support is implemented behind free-tier deployment opt-in. Groq Llama 3.1 8B Instant support is implemented behind Free Plan deployment opt-in. AI Horde offers an opt-in queued chat route with dashboard model and key setup, native discovery and cancellation. Image-aware automatic routing and incompatible pinned-route feedback are implemented. Remaining provider work includes live qualification and gateway-specific telemetry.
- The Memory view supports scoped search, editing, deletion and JSON import/export. The Files view supports personal and project workspaces with upload, download, create, edit and confirmed deletion. Scoped identity and persona settings generate IDENTITY.md and SOUL.md for conversation requests. Atlas answers standalone identity questions directly from the saved name. Scoped tool restrictions now narrow installation grants during execution and approval. Scoped execution ceilings now apply to chat and agent jobs, including resumed jobs.
- Owners can manage protected installation Markdown files and activate custom context. Chat supports first-message uploads and generated text, data and Word downloads. Conversation uploads support originals up to 50 MB. Remaining document work includes richer input formats and reading beyond the excerpt used for large text files.
- **Acceptance:** Change a setting, observe its effect on a real request, reload and restart to confirm persistence. Test a disabled provider and an unavailable primary. Verify member revocation during a file operation and reject imports that would cross scope or elevate permissions.

### Automatic memory and document context

- First checkpoint implements local opt-in capture, review and recall controls, scoped FTS5 ranking, retention and extractive context compaction. Named conversations now carry durable, source-linked summaries across restarts. Extend semantic consolidation and preservation of tool-result details after qualification.
- Scoped text section tools, optional image preparation and incremental artifact generation are implemented. Rich PDF, Office and ZIP text extraction and persistent indexing are implemented with bounded workloads. Remaining work includes hosted format qualification, OCR and higher-fidelity conversion. Test provenance and permission revocation throughout.

### Managed agents

- Schema 27 delivers the owner-only registry, publishing and grants, role-aware discovery, private named chat, per-agent provider order and execution budgets, scoped private notes and attachments, and owner-only interval jobs. Original Atlas sessions, credentials, project permissions and histories remain intact.
- The owner-only cognitive workspace now stores documents and approvals by agent ID. Qualify agent-scoped tool and connector permissions before exposing broader writes or event triggers. Add audited billed-token usage and monetary limits when provider usage data is available.
- **Acceptance:** An owner can publish and revoke access without granting an administrator management rights. Two members using the same agent retain separate contexts. A member using multiple agents cannot leak notes or attachments across agents. An experimental schedule cannot read any user's private context. Future proactive and continuous modes require authorized triggers, isolated state, reliable stop controls and resource tests before exposure.

### Persistent cognition

- Schema 28 delivers an opt-in owner-controlled worker with durable goals, permission-checked typed decisions, verified local observations, reviewed learned profiles, scoped job-status events and idle behavior.
- Schema 29 adds agent-scoped document proposals and durable approval receipts. Next, consolidate pending cognitive document reviews and existing approvals in the owner console. Qualify each additional action across restarts, revocation and duplicate events before exposing broader connectors. Add verified usage accounting once provider adapters expose it.
- Schema 30 adds owner-scoped experimental goal selection, evidence-linked lessons, independent agent notes, approved-topic SearXNG search, stagnation detection and provider recovery. Qualify a deployed end-to-end cycle with a live provider and search connector. Remaining work includes safe page retrieval, broader event ingestion within explicit scopes and separately metered usage.
- Schema 31 adds structured cognitive decisions, a capped corrective retry, health-based route ordering and recovery, and a real search readiness probe. Qualify the deployed route chain and check how the per-route diagnostics correlate with actual action completion.
- Configurable inference limits and reasoning controls are available by tier and agent. Hosted qualification should exercise a full-length reasoning response, a separate short final answer and fallback within the configured deadline.
- **Acceptance:** A goal progresses with no browser session, idles when it lacks a meaningful trigger, and resumes a saved decision after restart. Unauthorized actors, goals from other agents and ordinary private conversation data remain out of scope. Emergency stop invalidates all pending work for the selected agent. Extend hosted and target-VPS qualification before enabling higher-impact execution.

## 4. Integrations, tools and skills

In progress. Discord setup, token rotation, enablement, reconnect and status are available in the browser. Public GitHub metadata and deployment-configured SearXNG search have owner-managed installation toggles and owner/admin connection tests. Managed agents can receive an explicit SearXNG chat grant. Live Discord gateway, delivery and SearXNG deployment qualification remain open.

- Manage Discord, Telegram, GitHub, MCP and external API integrations in the panel. Add enable/disable, key rotation, connectivity status and failure feedback. Expose tool/skill registration, grants, approval policy, custom tool authorization and execution history.
- **Acceptance:** An admin configures and tests an integration from the browser. Disabling it removes its capabilities from subsequent runs. A member can request and track an approved tool action but cannot register a privileged tool or widen grants.

## 5. Automation, approvals and team administration

- Build controls for cron/timezone schedules, recurrence and heartbeat, notification channels, job progress, approval review, cancellation, retry and persistent results. Complete invitations, account and API token lifecycle, project membership, security audits and per-user/team usage limits.
- **Acceptance:** Schedule a task across a timezone transition, pause/edit/resume it and observe its next run. Restart during an approval wait, then approve in the browser. Verify duplicate delivery cannot repeat a completed write, revoked tokens stop working and usage limits hold under concurrent requests.

## 6. System operations and release qualification

- Add live CPU, memory and disk measurements, uptime, worker and provider health, redacted application logs, token usage and estimated costs. Implement configuration import/export, backup/restore and authorized service controls.
- **Acceptance:** Restore a backup into an isolated instance, verify scopes, credentials and data integrity, and exercise recovery from an invalid import. Test owner-only service actions and secret redaction. Run the install-to-first-chat scenario and routine administration on desktop and mobile against the approximately 1 GB deployment.

## Completion for every milestone

A feature is ready when its UI drives real authorized APIs, persists supported changes and displays observed progress, results or errors. Test the intended role, a denied role and cross-user/project boundaries. Include a migration and upgrade test when state changes, a desktop/mobile browser check for changed flows, and deployment notes for the operator. Record evidence and remaining gaps in [PROJECT_STATUS.md](PROJECT_STATUS.md).

The ClawUI cutover replaces the previous browser shell and legacy static console. Keep the seven viewport checks, live SSE replay test with mock inference, approval review and source-only error behavior in release acceptance. Live hosted SSE, image inference and Discord delivery still need qualification. Next, show each tool’s effective availability and restriction reasons in the Tools & Approvals view.

## Production stabilization follow-up

SQLite compatibility, staged systemd deployment and Discord connection diagnostics are implemented. Qualify the installer, backup and rollback on Ubuntu 22.04 and exercise real Discord connection failures. Opt-in Discord direct messages and linked-channel mentions use the existing account and project checks. Verified Discord linking, revocation and duplicate protection are implemented. Assistant names and purposes now support installation defaults and scoped overrides across conversations and agent jobs. Capability-aware temperature and top-p control is implemented for the approved Gemini and Groq routes. Provider settings show documented context limits and capabilities for approved models alongside the active Atlas output cap. Next, show the applicable model limits in the conversation route picker using the existing conversation-scoped authorization. Keep the targeted security review and low-memory measurement as release qualification.
