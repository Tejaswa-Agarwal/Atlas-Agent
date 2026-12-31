# Atlas tasks and resume plan · 2026-12-31

Source baseline: `atlas-clawui` `76d510a81cea05728c5cb9247e3c99d941514e1b`, v0.9.3/schema 57 as of the docs-only handoff. `main` was older at `fbe6cccba732dcf16b08714fc3065bc8e790a6f0`. Recheck before coding. This backlog is not authorization to deploy, run real provider requests, use private data, merge code or enable autonomous work. Resume only when the owner asks. [HANDOFF](HANDOFF.md) contains state/commands; [ROADMAP](ROADMAP.md) contains all twelve milestone requirements.

## Completed checkpoints (do not redo)

- [x] Owner setup/invite/login, role/permission boundaries, browser-first chat, versioned APIs, durable SSE and conversation/session history (source and disposable tests).
- [x] Approved scoped execution, receipts/leases/replay/cancel, extensible MCP/custom HTTP/pinned skills/sandboxed worker core (offline gate).
- [x] SearXNG primary/fallback and approved pinned public webpage fetch (offline; live qualification separately).
- [x] Account lifecycle schemas 48–55, recovery/TOTP, private export/deletion, role-based ownership transfer (disposable account tests).
- [x] Milestone 4 document/index/library/folders/lineage/subprocess queue and recovery, exact bounded format matrix (offline gate; production resource/fidelity open).
- [x] Phase 2 dashboard redesign and 42 comparison captures, bounded SQLite snapshot retry, latest 319 offline checks. Owner/hardware/staging review still pending.
- [x] Approved Hybrid visual handoff files saved on `atlas-clawui`; not implementation.

## P0 — Safe resume and release qualification (first)

- [ ] **Gate and baseline**: read AGENTS, HANDOFF, PROJECT_STATUS, ROADMAP and applicable audits. Fetch current refs and inspect dirty state. Record actual branch/SHA, source and deployed version independently. Review Phase 2 captures at `docs/dashboard/phase-2/README.md`, owner feedback, and whether Hybrid implementation is now requested. Acceptance: no uncommitted work discarded, no unreviewed code promotion, explicit owner direction; no Milestone 5/autonomy before approval.
- [ ] **Restore development confidence**: clean Python 3.12 environment + correct Node build + optional test dependencies. Run production Vite build, offline pytest including queue/library/account/permissions and SQLite compatibility, then six browser scripts in HANDOFF. Acceptance: actual counts, exact revision and environment recorded; any failures explained and repaired without weakening assertions, optional live skipped explicitly. Maintain tested 360–1920 px sweep, 31-surface 390/1360 and narrow interaction cases.
- [ ] **Scheduler contention**: isolate prior `Queue.tick` lock in `app/workers/queue.py` with concurrent WAL readers/writers and active browser/job writes. Retain narrow 50 ms one-time stale-snapshot retry on initial permission update only (`007cb47`). Acceptance: finite retry, unrelated errors propagate, no duplicate claims/publications/delivery; restart, revocation before publication, cancellation and contention tests on supported SQLite 3.37.2/3.53.1 or explicitly recorded version. Run staging concurrency separately; report uncertainty.
- [ ] **Real lightweight host qualification**: representative synthetic upload/download, PDF/Office/image and concurrent chat/queue cases on 1 GiB controller target with worker measured independently. Preserve documented bounded parser/renderer ceilings, don't solve by raising them silently. Use `scripts/check_document_capacity.py` for disposable 512 MiB per-process check; optional LibreOffice limits and actual cgroup/host measurements are separate. Acceptance: controller + workers, peak RSS, CPU/I/O, latency, timeout/restart/abort and no duplicate output recorded; no uncontrolled memory or production data.
- [ ] **Physical phone and accessibility**: owner test at mobile viewport/real keyboard, focus return, screen safe areas, drawer scroll history, compact auth, attachments, approval, long Files selections, loading/error and both themes; compare actual role visibility and permission denials. Acceptance: no clipped actions, keyboard focus reachable, labels/accessibility, screenshots synthetic; emulated results not conflated with device.
- [ ] **Production deployment preparation**: confirm running service/layout and exact version privately, inspect backup/recovery, stage matching source/static assets/migrations on disposable host first. Acceptance: tested matching backup restore and repeat schema upgrade, existing source bytes/history preserved, exact health/HTTPS/CSRF/SSE verification and rollback documented; owner signs off before actual production change.

## P1 — Hybrid visual implementation (owner-requested only)

- [ ] Read [approved Codex prompt](designs/hybrid/Atlas-Codex-Prompt.md), [spec](designs/hybrid/Atlas-Hybrid-Spec.md), [index](designs/hybrid/Atlas-Hybrid-Index.json). The visual target is the exact latest Figma frames, not the current app, old PDFs or reference OpenClaw. Baseline reviewed SHA `80f55ab9ff49a6476858c0bc57a171b710d1aaa3`; reconcile drift. Do not modify Figma and do not implement based on inaccessible frames. If read access fails, record the exact node/error and ask for the needed approved reference, do independent verified work.
- [ ] Foundations/responsive shell: shared tokens/local fonts/licenses, desktop 64 px rail plus history, mobile 310 px drawer at 390 px viewport, pin authorized Administration/settings/account, only date-grouped history scrolls. Test both themes, desktop/phone, intermediate widths, real focus/overflow/touch. No screenshot-as-app, absolute exported canvas or heavy new framework.
- [ ] Compact auth: current user flow (email-first registration where enabled, invitations, owner claim, verification, recovery, 2FA), compact password form, Other options for bearer/manual invitation. Test success/denial, no hard-coded identities or fake notifications.
- [ ] Full chat lifecycle: real model/assistant selectors, direct attachments, skill/tool options, scoped history, streaming/Stop/retry, background progress, edit/regenerate, inline approval, file previews only on demand. Preserve current authorization/actual API result, labels and phone composer above keyboard.
- [ ] Full management screens: Projects/Files/Automations/Memory, provider and owner management, account/settings, runtime/integration surfaces; implement only existing safe backend contracts. Map each Figma ID/role/API/route to real controls and acceptance tests; record legitimate divergences with screenshot/reason. Rerun complete regression and review both themes before considering promotion.
- [ ] Keep Hybrid work UI-focused; do not start memory expansion/cognition or deployment unless separately approved. Deliver reviewed slices, update docs after each.

## P2 — Feature milestones after P0/owner approval

- [ ] **5 — Memory/context**: consolidate opt-in capture and scoped SQLite FTS5 retrieval, dedupe, provenance, retention and bounded summaries/context by model. Preserve user/project/managed-agent cross-product authorization. Acceptance: synthetic cross-scope denial, deleted/revoked/duplicate/expired data, summary provenance and budget tests.
- [ ] **6 — Provider reliability**: qualify real free-route hosted SSE, structured outputs/vision, fallback/cooldowns, model/token limits and usage provenance (reported vs estimated vs unavailable). Explicit opt-in only; no paid routes, secret leakage, capability fabricated from model names or tests using private prompts. Use deterministic mocks first; canceled/stream interrupted and fallback tests plus quota controls.
- [ ] **7 — Integrations**: Telegram remains backlog; continue Discord and scoped external connectors using existing identity linking, memberships and services. Synthetic end-to-end tests, explicit live authorization, revoke/retry/dedupe, privacy-safe delivery, no background "success" without confirmation.
- [ ] **8 — Cron/time zones and durable background jobs**: explicit user schedule, IANA zone transitions/DST, pause/resume, due-run idempotency, restart during review/approval, revoked capability fences. User-requested schedules allowed; experimental unsolicited autonomy remains frozen. Do not create duplicate delivery or silently activate schedule.
- [ ] **9 — Security/quota**: deepen cross-scope and account revocation tests; concurrent user/team quota enforcement, prompt-injection isolation, exact source/approval/lease revalidation. Preserve owner role checks and sensitive field suppression. Reconfirm backup/private data boundaries. Account email delivery is tested locally (TLS/STARTTLS), real approved relay remains unverified.
- [ ] **10 — Infrastructure**: controlled monitoring and redacted health/worker status, resource limits, staged backups, restore and rollback of matching schema/app; one-controller ~1 GiB target. Do not log credentials, private records or full environment.
- [ ] **11 — UX and accessibility**: actual keyboard and assistive technology, mobile safe area, scoped errors and retry, permission feedback, responsive screenshots; preserve backend functionality and API routes.
- [ ] **12 — v1.0 gate**: fresh disposable setup → invited member chat; exact version upgrade/restore with existing synthetic data; streaming/images, tool approvals, integrations, job recovery, backup/rollback and representative resource use. Publish status only after owner approval and verified source/build/deployment separately. v0.9.3 is still experimental; no v1.0 claim.

## Remaining Milestone 1–4 follow-ups (do not conflate with passed offline gates)

- Durable effect promotion/recovery after committed effects and exact usage accounting remain follow-up; test idempotency with scope revocation before reusing stored effects. Hosted long-running/worker load remains open.
- MCP interactive delegated OAuth and broader controlled large-file sandbox interchange / capability telemetry remain backlog; approval and allowlisted/pinned transport unchanged.
- Hosted public web retrieval/search qualification and safe resource/fidelity tests only on configured approved connectors; no arbitrary host expansion.
- Per-format document fidelity, parser limits, authenticated no-store previews and larger job quota/revocation on actual staging. Read DOCUMENT_AUDIT and don't claim unrestricted file transforms. Existing optional LibreOffice Impress vs Calc limitations are recorded.

## Cross-project client contract

- [ ] If asked to work Atlas Android, use its separate repository/AGENTS/HANDOFF, exact API contract and independently verify signed APK/native device. Server routes must remain backward compatible or explicitly versioned with migration. A backend shipped commit does not ship Android UI.
- [ ] Avoid mixing Atlas-Agent with the separate OpenClaw Go port or other family apps. Changes and secrets remain project-local; do not assume shared deployment, identity or databases.

## Suggested limited-session Codex prompt

> Read AGENTS.md, HANDOFF.md, TASKS.md, then the relevant source and tests. Confirm current remote branch, SHA and dirty tree compared with the handoff baseline; preserve all other work. Choose the specific authorized unchecked task. Work on a small safe slice with synthetic data, no production/paid/live changes. Test the actual user entry point and failure/permission boundaries. Save a reviewed checkpoint to a permitted branch, verify the remote SHA, and update current handoff/tasks/status/changelog with actual tests and remaining work. Never claim deployment or green tests not verified; leave safe partial progress if session ends.

Before ending each coding session update this list with evidence (commit, test names/count, failures/skips, limitations) and HANDOFF's current summary; retain historical useful notes. Only mark complete a verified result.
