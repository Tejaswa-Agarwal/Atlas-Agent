# Atlas development roadmap

Current priority on atlas-hybrid-ui is the [Hybrid redesign](designs/hybrid/PARITY.md). Offline sources verified. Stages 1–6 have implementation checkpoints. Stage 7 remains open for detailed geometry, interaction, accessibility and device testing. Populated projects, file libraries and active response actions have fixture coverage. History, archive, workspace lists and selected editor flows have disposable browser coverage. Next qualify the remaining editor, error, accessibility and device matrix before owner review. Milestone 5 and autonomy remain paused.

Atlas is working toward a stable v1.0 as a reliable, lightweight, multi-user AI assistant. Keep one controller process, SQLite WAL, static web assets and an approximately 1 GB RAM deployment target. Run expensive optional workloads on isolated workers as needed. Develop one usable slice at a time, starting with long-running execution. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the current baseline and verification.

## Milestone 4 offline gate passed

Phase 2 passed offline dashboard checks. [Review the desktop and phone comparisons](docs/dashboard/phase-2/README.md) and obtain explicit owner approval before Milestone 5. Verify touch keyboards on hardware, repeat concurrent scheduler tests on staging and qualify the build on the target VPS before production. See PROJECT_STATUS.md for the bounded WAL retry and remaining uncertainty. Keep autonomous development frozen.

The document and file workflows passed the [seven offline checks](DOCUMENT_AUDIT.md) within the documented format, resource and isolation limits. See [project status](PROJECT_STATUS.md#milestone-4-verification) for test totals and exclusions. Atlas remains v0.9.3 on schema 57.

Before production rollout, qualify representative concurrent workloads on a 1 GB host and verify live model behavior with explicit opt-in. Milestone 5 has not started. Autonomous development remains frozen.

## Account lifecycle and security

Schemas 48–55 cover profile and device management, invitations, optional verified registration, SMTP, recovery, TOTP, administration, private export, resumable deletion and ownership transfer. Chromium exercised account workflows at 390px and 1280px and owner setup in a disposable installation. Local TLS and STARTTLS mail delivery passed. Hosted Gmail and Zoho delivery, production upgrades and VPS load checks belong to release qualification. See the [account audit](ACCOUNT_SECURITY_AUDIT.md).

The account regression gate passed with 274 offline tests and 32 focused SQLite 3.37.2 checks. Priority 4 is next. Autonomous-agent development stays frozen.

## Development order for v1.0

The [OpenClaw comparative audit](OPENCLAW_AUDIT.md) adds a small UX sequence and identifies search fallback as the next backend slice. Role-aware destination search is verified. Integration sections are verified. Transcript follow controls are verified. Bounded SearXNG fallback is implemented and verified. Deployment-approved public webpage retrieval is implemented.

1. **Long-running execution, configurable limits, checkpointing and task recovery.** The safety gate for scoped extensible tools is verified. Schema 35 adds versioned tool reviews and requires a live lease at receipt reservation and execution. Checkpoint replay and publication recheck guarded tool access. Promotion after committed effects remains follow-up work. Durable copy and ZIP work belongs to priority 4, exact provider accounting to priority 6 and production resource qualification to priorities 10 and 12.
2. **MCP integration, custom tools, skills and sandboxed execution.** The core gate is implemented and qualified on disposable installations. Atlas supports SDK-backed Streamable HTTP, isolated stdio, pinned legacy SSE, OAuth2 Client Credentials, bounded discovery and protected MCP actions. It includes reviewed ZIP and Git-mirror skills, scoped custom HTTP tools, and optional reviewed Python and restricted shell workers with authenticated chat artifacts. Personal, project and explicit managed-agent grants are checked against the durable approval and receipt pipeline. Interactive delegated OAuth, richer capability telemetry, large sandbox file interchange and production qualification are tracked in the [Milestone 2 completion audit](PROJECT_STATUS.md#milestone-2-completion-audit).
3. **Web search providers, fallback and safe webpage retrieval.** Build on SearXNG and the existing chat search grant. A deployment-approved SearXNG fallback with visible diagnostics is verified. Public HTML and text retrieval is implemented for approved HTTPS hosts, with DNS pinning, deadline and byte caps, same-host redirects and untrusted excerpts. Hosted qualification remains open.
4. **Advanced document processing, editing, conversion and generation.** Extend scoped extraction, indexed document sections and streamed artifacts. Verify representative formats for fidelity and provenance. Bound parser and storage use, and test cancellation, permission revocation and authenticated downloads.
5. **Memory consolidation and intelligent context management.** Extend opt-in memory capture, SQLite FTS5 recall and durable conversation summaries. Verify deduplication, retention, provenance and relevance within model context budgets. Preserve private and project scope boundaries.
6. **Provider reliability, model capabilities and usage accounting.** Qualify streamed fallback, image routing, queue recovery and model limits across configured providers. Show the active route and distinguish provider-reported usage, estimates and missing data. Preserve deployment pins and free-only routing policy.
7. **Telegram, Discord improvements and external integrations.** Reuse account linking, project permissions and existing application services. Verify live delivery, revocation, retries and duplicate handling through supported channels.
8. **Cron, timezone-aware scheduling and persistent background jobs.** Build on the interval scheduler and durable queue. Verify timezone transitions, pause/resume, restart during an approval wait, and duplicate protection for user-configured schedules.
9. **Security, account management, permissions and usage quotas.** Build on the account lifecycle milestone with project permission review and per-user or team quotas. Test revocation, concurrent quota enforcement and cross-user access across API, browser and messaging clients. Apply these security requirements throughout earlier milestones too.
10. **Infrastructure monitoring, backups, restoration and deployment reliability.** Add resource and worker health metrics and redacted logs. Exercise backup, restore and rollback on an isolated instance, then measure install, upgrades and routine workloads on an approximately 1 GB Ubuntu VPS.
11. **UI/UX improvements and outstanding QA findings.** Chat-first history, first-send titles, private history clearing and inline approval are implemented. Resolve remaining browser and accessibility issues and expand long-running job progress in chat as task recovery matures. Retain the desktop and mobile viewport checks, keyboard navigation and approval feedback.
12. **Comprehensive live testing and stable v1.0 release qualification.** Verify fresh install through first member chat, upgrades with existing data, hosted streaming and images, tool approvals, integration delivery, restart recovery and backup restoration. Record environment, results and resource measurements before declaring v1.0 stable.

## Existing capabilities

- v0.8.0 shipped browser owner setup, authentication, invitations, scoped member chat and provider configuration.
- v0.9.0 shipped durable conversation runs, provider token streaming, scoped SSE replay, Stop, edit and resend, regeneration, named and searchable history, attachments and the responsive console.
- v0.9.3 builds on that foundation with the ClawUI-derived shell, scoped execution ceilings, configurable provider routing, a live model picker, SQLite-backed memory and document indexing, streamed artifacts, Discord controls, SearXNG search and owner-managed agents. Existing API clients, credentials, histories and project permissions remain supported. The implementation and verification details are in [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Autonomy development freeze

Autonomous agents, experimental cognition, self-directed goals, motivation systems, independent research loops and proactive heartbeat development are on hold. Resume work in these areas only when explicitly requested. Existing implementations, database records, configurations, owner controls and experimental agent functionality remain available under their current policies. This freeze applies to development priorities. User-requested execution, user-configured schedules and web retrieval for the assistant remain on the v1.0 roadmap.

Schemas 27–31 retain the managed-agent registry, cognitive worker, review receipts, experimental goals and notes, and cognitive inference diagnostics. The disposable live NVIDIA/SearXNG qualification remains part of the verification record. Production Blaze qualification remains pending.

## Completion for every milestone

Ship authorized API behavior and the relevant browser controls together. Check persistence and scope boundaries, test cancellation and restart behavior where applicable, verify migrations against existing data, and exercise changed browser flows on desktop and mobile. Record what passed and what remains in [PROJECT_STATUS.md](PROJECT_STATUS.md).
