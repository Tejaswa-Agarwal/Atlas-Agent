# Atlas project status

**Hybrid access review (67748c4)** · Manual invitations and bearer sign-in passed mobile and desktop Chromium checks. The offline viewer pairs 254 images with 250 distinct screens. Drawer selection and role checks passed. Account menu ca7f83f passed for both roles. Restricted routes a76ee59 checked separately from missing pages. Chat picker checks passed at f1563d7. Preferences and attachment removal passed. Scoped attachment selection 111b0b4 passed personal file staging and project revocation tests. Check remaining chat dialogs. See designs/hybrid/PARITY.md.

## Atlas Hybrid · in progress · 2026-12-14

Interrupted responses remain in the transcript. Local draft restoration, cancellation, partial response inspection and explicit provider throttling passed on disposable controllers at 390 and 1440. Reload removes the retry draft.

Member uploads show the destination, individual removal and measured progress. Empty and delayed listings, forced listing failure and retry passed in both themes. Library uploads retain unfinished files after failure. A deterministic 429 on file two and a committed upload with a lost success response passed in Chromium at 390 and 1440 in both themes. A user-confirmed replay of an uncertain request can still duplicate a file.

History and Archive now have scoped search, direct private restore and draft recovery checks. Shared restore stays in conversation settings. Memory, Automations, Team, Integrations and System use the Hybrid lists. Notes, schedules and invitations open inline. Cancelling deletion preserves unsaved edits. No controller change, migration or new dependency.

Disposable Chromium passed search, restoration and scope checks in both themes at 390 and 1440. Editor coverage includes forced colors, a reduced height, a long unbroken note, keyboard save, reload, Escape, cancel and confirmed deletion. Operator tests passed for owner, administrator and member visibility. The seven-width workflow and initial owner setup passed at 52ff87f before the note confirmation refinement. The separate approvals run returned success at both widths and logged an APScheduler Queue.tick cancellation during shutdown. No live provider, mail or device qualification.

Populated project and file screens, scoped toolbar and selection, reload recovery and active conversation review cards are implemented. The populated Chromium fixture passed at 320, 390, 768 and 1440 px in light and dark modes, including viewer revocation and a forced queue lookup failure. Library job and batch suites passed 19 tests. A focused chat, recovery and project selection passed 11 tests with 17 deselected. Approval and cross-account browser checks passed at 1280 and 390. A mobile slide timeout did not recur on subsequent retries. The controlled library race has independent regression coverage. No live services were used.

v0.9.3, schema 57. The [offline package and coverage map](designs/hybrid/PARITY.md) supersede the Stage 0 access blocker. Branch atlas-hybrid-ui now includes the shell, compact access, composer and history, workspace navigation, personal preferences, operator overview and document reader. No data migration. Advanced editors and interaction variants still require individual alignment and qualification. Keep the release gate closed.

The production frontend build passed with a 591.33 kB entry chunk (183.71 kB gzip, previously 584.59 and 182.15). Vite still warns above 500 kB. The backend suite passed 319 tests with 10 opt-in live checks skipped and two deprecation warnings. The new activity assertions passed in a separate four-test conversation run. See [review evidence](UI_REVIEW.md) for browser coverage and limits.

## Phase 2 · pending owner review · 2026-12-13

Atlas v0.9.3, schema 57, branch atlas-clawui. [42 visual comparisons](docs/dashboard/phase-2/README.md) at 143eca0 and [design notes](UI_REVIEW.md). The content changes through a0c32fa cover chat, project files, assistant preferences and administration, approvals, providers, extensions, team, operations, access and personal settings. No schema or dependency changes. Protected operations still require server authorization.

- Production build passed with a chunk warning at 572.86 kB, 178.36 kB gzip. Full regression passed 319 tests with two warnings. Nine opt-in live inference tests and one live cognition test skipped.
- Disposable Chromium runs passed check_stitch_browser.py at 360, 390, 430, 768, 1024, 1440 and 1920px. The 31-surface check passed at 1360 and 390px. Chat, account, workspace and approval browser scripts passed at 1280 and 390px including reconnect, approvals, denial, background controls, account recovery, keyboard navigation and role boundaries.
- Queue and job checks passed 12 tests each on SQLite 3.37.2 and 3.53.1. Reproduced a stale WAL snapshot and bounded the first queue write retry in 007cb47. No lock in the final sweep. Historical lock cause remains uncertain. The approval fixture logged a cancelled scheduler tick during shutdown after both widths passed. No production concurrency claim.
- Automatic tools use English task cues, selected skills or attachments. Manual control covers tool mode and skill selection. Individual tool permissions remain in settings. Full accessibility, physical keyboards on phones, live connectors, production hardware and rollout remain unverified. No deployment. Keep Milestone 5 gated on owner review.

## Earlier results

## Dashboard redesign · 2026-12-13

Atlas v0.9.3 on schema 57. [UI review and captures](UI_REVIEW.md) describes the official reference, new rail and contextual navigation, settings, contextual actions and retained differences. Frontend code through 76a85b8, verification scripts through ac4eb2d. No backend, dependency, migration or autonomy changes. Build and deploy the entire static bundle as documented in README.md. Restore the previous static directory to roll back.

- TypeScript and Vite production build passed with a main chunk warning (570.46 kB, 177.52 kB gzip). Full regression with optional PDF and office dependencies passed 317 tests with two dependency warnings. Nine opt-in provider tests and one live cognition test skipped.
- Chromium with disposable controllers and deterministic providers passed scripts/check_stitch_browser.py at 360, 390, 430, 768, 1024, 1440 and 1920 px, including setup and role-specific views. Captured 173 screenshots locally. scripts/check_workspace_browser.py, scripts/check_account_browser.py, scripts/check_chat_browser.py and scripts/check_stitch_approvals.py passed at 1280 and 390 px. Covered keyboard and role filtering, integrations, account recovery and transfer, files, history, SSE reconnect, background work, protected approvals and denial across accounts.
- During the final seven-width sweep one scheduler tick reported SQLite database locked at app/workers/queue.py line 69. The sweep completed without a failed assertion. Cause and production impact remain unverified. Investigate separately under concurrent writes. Browser emulation does not establish hardware touch behavior, VPS resource qualification or live provider performance. No production deployment.

**ClawUI frontend cutover.** Atlas v0.9.3 uses the adapted ClawUI navigation, palettes, access layout and chat presentation with Atlas’s API-backed React screens. Build the browser assets before deploying. Existing dashboard links remain valid through aliases and redirects. The cutover uses the existing SQLite schema, browser sessions, provider configuration, history and project permissions. [Architecture](ARCHITECTURE.md) · [Notices](THIRD_PARTY_NOTICES.md)

Atlas v0.9.3 uses SQLite schema 57. The active goal is a stable, lightweight, multi-user AI assistant on an approximately 1 GB RAM deployment. The [v1.0 roadmap](ROADMAP.md#development-order-for-v10) defines the twelve priorities in delivery order.

## Milestone 4 verification

The Milestone 4 offline release gate passed on atlas-clawui at implementation checkpoint d0e334e. The full Python suite passed 317 tests with zero failures and two dependency deprecation warnings. Nine live inference checks lacked opt-in and one live cognition check stayed frozen. A separate SQLite 3.37.2 run passed 66 focused tests with optional PDF, OCR and rendering dependencies. The production frontend build passed with a large bundle warning. Chromium at 1280px and 390px verified throttled upload cancellation and byte-identical retry, folder rename, document previews, PDF page assembly, workbook editing and export, slide image insertion, render cancellation and retry across reload, image resizing and archive operations.

Atlas v0.9.3, schema 57. The Files library supports scoped folders, rename, search, sorting, uploads, downloads and batch operations. Chat artifacts retain lineage and support revisions and saving to Files. New work uses the existing SQLite queue for bounded copies, archive operations, PDF and Office processing and image derivatives. The controller rechecks sources, membership, destination, quota and lease before committing outputs with a receipt. Restart repeats unpublished staging. Completed jobs cannot be republished by retrying the same request.

The [document audit](DOCUMENT_AUDIT.md) maps the seven gates to implementation, tests and limits. Structured data readers, optional OCR, table detection, Word and PDF reports, workbook and slide charts, scoped previews, image edits, approved multi-file sandbox analysis and isolated rendering have disposable fixture coverage. Credentials and production files were not used.

A populated schema 56 database upgraded to 57, restored from its pre-upgrade backup and upgraded again with file bytes and timestamps preserved. Nineteen document and library checks passed under a 512 MiB per-process address-space ceiling with the optional LibreOffice test deselected. The system cgroup was read-only. Production load on a 1 GB VPS and live model fidelity remain unverified.

Files uses one folder level and flat archives. Copy and publication hold the writer for a bounded transaction. PDF editing covers page assembly. Word and slide replacement works within a single text run. Workbook edits write text to existing non-formula cells. Worksheet PDF output is a data listing. External links or embedded objects can prevent transformation. See [supported formats and limits](README.md#optional-readers-and-conversion).

## Account lifecycle verification

The account milestone passed its disposable-installation gate. The full suite passed 274 checks with ten opt-in live tests skipped (nine inference and one frozen cognition check). SQLite 3.37.2 passed 32 focused checks. Chromium passed the account lifecycle including ownership transfer at 390px and 1280px, plus the dashboard sweep at seven widths from 360px to 1920px and initial owner setup. The production frontend built with the existing chunk-size warning. Local implicit TLS and STARTTLS SMTP passed. External email delivery and a production rollout remain unverified.

Schema 55 adds session-bound ownership offers with both parties' credentials, role-based owner checks and permanent bootstrap token retirement. The recipient must clear active work and review disabled schedules. The first regression run exposed three outdated migration fixtures. Rebuilding an actual schema 12 database and comparing legacy user columns in schemas 8 and 11 resolved them.

Schemas 53 and 54 add normalized profile pictures, scoped private ZIP exports, and password-confirmed deletion with TOTP when enabled. Deletion immediately revokes access and strips private records, retaining a minimal tombstone for shared authorship and audit continuity. The background file cleanup retries on restart. The owner remains protected. The focused privacy and migration suite passed 13 checks, including an interrupted file cleanup and a shared-project preservation test.

Schema 52 adds optional TOTP, replay protection, one-use hashed recovery codes and distinct throttling buckets for login, recovery, invitation, registration and sensitive settings. Password rotation and resets preserve an enrolled factor. A deployment bearer credential remains a separate machine credential. Twenty-six focused tests and disposable Chromium at 390px and 1280px passed.

Schema 51 adds owner-opted-in public registration with a configurable account ceiling. The emailed token verifies the mailbox before the new member chooses a username and password. Invitation-only remains the default. Optional invitation email and password-change notifications use the same relay. Twenty-three focused API tests and the 390px/1280px Chromium signup workflow passed with disposable email.

Schema 50 adds owner-configured TLS SMTP, encrypted relay passwords, test delivery, verified email changes and generic email recovery requests. The previous address stays active until confirmation. Relay and token flows passed 22 API tests and Chromium at 390px and 1280px with disposable mail fixtures. Gmail and Zoho delivery remain production-unverified.

Schema 49 adds Team search and status filtering, account suspension and reactivation, admin credential revocation, and owner-assisted password recovery. Recovery links expire after 15 minutes, are stored only as digests and are consumed in the same transaction as password rotation and browser session revocation. Suspension cancels active work and revokes credentials. Twenty-three focused API tests and Chromium at 390px and 1280px passed.

Schema 48 adds personal profile editing, password rotation, remembered sign-in and individual or all-device browser session revocation. Existing sessions and passwords migrate. A username change requires the current password. Nineteen focused tests, eleven SQLite 3.37.2 tests and Chromium at 390px and 1280px passed. The production frontend built. The browser found a consumed invitation remained in the UI after sign-out. A successful sign-in now clears it.

The [account audit](ACCOUNT_SECURITY_AUDIT.md) records the starting gaps and verification. Advanced document work has yet to begin in this sequence.

The comparative audit, four implementation checkpoints and final verification are complete for the scoped pass. The full offline suite passed 244 tests with ten live opt-in skips. SQLite 3.37.2 passed 18 focused checks. Chromium passed the seven-width dashboard sweep and owner setup, plus the separate chat and focused workspace workflows at 390px and 1280px. The expected Vite chunk-size warning remains. Production provider and VPS qualification remain pending.

### Approved public webpage retrieval

Tool-enabled browser chat and its durable jobs can retrieve HTML or text from exact HTTPS hosts listed in `ATLAS_WEB_FETCH_HOSTS`. Installation, user and project restrictions apply, and managed agents require their own grant. DNS answers must all be public and the connection uses a validated address. Up to two same-host redirects are validated separately. The returned text is bounded and labeled as untrusted. Query strings, authenticated pages, dynamic rendering and cross-host redirects are outside the current contract. The focused transport, MCP and inventory suite passed 26 checks. Chromium passed the setting and tool workflow at 390px and 1280px on disposable fixtures, and the production frontend built. The final offline suite passed 259 tests, including 33 focused checks exercised separately on SQLite 3.37.2. Ten opt-in live checks were skipped. Hosted HTTPS retrieval remains pending.

### SearXNG fallback

An optional deployment-controlled fallback is available for ordinary and managed chat search under the existing `web.search` permission. The controller makes at most two requests within ten seconds. It can fail over on rate limits, timeouts, network failures and transient service errors. A successful empty response and configuration errors keep their original behavior. The connection check displays a sanitized primary issue when the backup responds. Twenty-three focused tests and Chromium at 390px and 1280px passed with deterministic responses. No live provider requests were made.

A pinned source comparison with official OpenClaw identifies the current UI and Milestone 3 improvements. See [the comparative audit](OPENCLAW_AUDIT.md) for findings, references, and acceptance checks. The first UX checkpoint centralizes route visibility and adds role-aware keyword search with keyboard selection. The frontend build and disposable Chromium navigation passed at 390px and 1280px. Integrations now groups Connections, MCP servers, Skills, HTTP tools, Sandbox and Capability access by permission. Its sections are deep-linkable, and inactive management panels issue no requests. Chromium checked reload, back navigation, role boundaries and a real fixture connector test at 390px and 1280px. The transcript displays Jump to latest when the reader scrolls away, preserves that position during streaming, and restores follow on request. Chromium verified this at 390px and 1280px. The pinned baseline exposed two stale browser assertions for the approval region and optional image resizing. The browser fixtures now use the current label and advertised resize capability.

### Execution-engine audit for extensible tools

| Requirement | Status | Verified behavior or remaining work |
| --- | --- | --- |
| Owner and scoped limits | Completed | Controller limits bound time, turns, tool calls, text input, output, retries and concurrency. User, project and agent limits can narrow them. Text input uses a conservative estimate. |
| Durable background execution, checkpointing and recovery | Completed for supported tasks | Named chats use the SQLite queue and preserve context, attachments, route selection, consumed budgets, tool outcomes and approval waits. Completed replies and artifacts are committed together. |
| Persistent approvals and duplicate action prevention | Completed as an execution interface | Protected extensions request approval for a versioned tool and specific arguments. The decision grants permission. Dispatch claims a durable receipt under the active lease. Restart never repeats an ambiguous external call. Existing file review is preserved. |
| Cancellation and revocation | Completed for the local executor and current MCP adapter | Stop and pause invalidate the active lease. Guarded results are rechecked before cache reuse, provider replay and browser transcript publication. An already accepted remote request may continue on its server after Atlas cancels it. |
| Provider and state diagnostics | Implemented on supported routes | Background retries and fallback preserve checkpoint data. Truncation, rate limits, timeouts, partial output and the last attempted model are visible. |
| Interactive promotion | Partial | Atlas can promote before first dispatch or before the first eligible tool batch. Once tool effects have run, promotion into a durable job remains unavailable. |
| Broad artifact recovery | Deferred to document processing | Large PDF/Word drafts and short file sources recover. Streamed copy and ZIP staging keep their existing interactive paths. |
| Exact provider token accounting and production performance | Deferred | Provider accounting belongs to priority 6. Production memory, load and deployment qualification belong to priorities 10 and 12. |

### MCP first checkpoint

Owners can configure multiple preapproved Streamable HTTP endpoints or sandboxed local stdio profiles in **Integrations & Connectors → MCP connections**. The optional official MCP SDK negotiates capabilities. Owners can test connections, browse tools, read resources, inspect argument-free prompts, manage personal or project read grants, and view sanitized activity. Imported configurations start disabled. The host policy blocks redirects and unapproved addresses. Chat and its background queue select up to four relevant tools from explicitly granted read-only capabilities. Revoking a grant or changing a definition fences in-flight and saved results.

### Protected MCP tools

Schema 38 preserves existing read grants and adds an owner policy for approval-only grants. Tools with unknown or destructive effects require review. An annotated tool can run without review only after the owner explicitly grants verified read access. Ordinary background chat supports approval-only grants. Review displays the target, tool and validated JSON arguments. Atlas checks the current grant at approval, before invoking the tool, and before publishing its result. A new grant cannot reactivate an old review. A durable receipt prevents resending the same operation within the same task after an ambiguous result. An accepted remote call can continue on its server after Atlas disconnects.

Chromium passed discovery, protected grants, inline approval, real Streamable HTTP dispatch and revocation at 390px and 1440px. The disposable controller process peaked at 94 MiB RSS after two calls with deterministic inference. The SQLite 3.37.2 focused suite passed 22 checks. The full suite passed 211 tests with ten opt-in live checks skipped.

### Approved executable profiles

Deployments can pin fixed Python programs by SHA-256. Owners can test isolation and grant or revoke the pinned program for a user or project under **Integrations & Connectors → Approved executables**. Tool-enabled standard chat passes short text as JSON to a separate sandbox and receives a bounded JSON result. Replacing the program invalidates old grants. The worker uses fresh temporary storage, namespaces, seccomp, CPU and memory ceilings, a deadline and cancellation cleanup. Chromium at 390px and 1440px verified the startup probe, grant, chat execution and revocation with deterministic inference and a real Bubblewrap worker. The disposable controller process peaked at 81 MiB RSS. This measurement excludes the child worker and Chromium. The SQLite 3.37.2 focused suite passed eight checks. The full suite passed 213 tests with ten opt-in live checks skipped.

### Pinned Git skills

Owners can import inert skills from deployment-approved bare Git mirrors at exact commits. The importer bounds directory listing, file size, total text and run time, rejects symbolic links and submodules, and uses the existing ZIP validator and scope policy. The owner view displays the source alias, commit and directory and can review individual references before enablement. Imported versions start disabled. Replacing a skill revokes prior grants. Chromium verified import, reference review, enablement, pinned replacement and removal at 390px and 1440px. The local controller fixture peaked at 80 MiB RSS, excluding Git subprocesses and Chromium. SQLite 3.37.2 passed six focused checks. The full suite passed 215 tests with ten opt-in live checks skipped. The added owner reference preview also passed focused checks after the full run started.

### Managed-agent MCP and skill grants

Owners can grant a specific read-only MCP tool or enabled skill to a managed agent. Private managed chat intersects the agent's permissions and exact versioned grants with the user's personal scope and installation policy. The executor rechecks these grants before a call, checkpoint replay and publication. The managed chat skill picker shows only authorized skills. Scheduled and autonomous execution retain their previous capabilities. Shared managed chats remain outside this slice. Chromium passed grant, skill selection and revoke at 390px and 1440px. The disposable controller peaked at about 97 MiB RSS. Sixteen focused checks passed on SQLite 3.37.2. A delayed MCP fixture verified that revocation during a call suppresses the returned data. The full suite passed 217 tests with ten opt-in live checks skipped. The additional in-flight revocation assertion passed separately.

### Protected MCP in managed chat

Owners can authorize approval-only MCP tools for a managed agent separately from read-only access. The user must also hold a matching approval-only grant. Durable review resolves the agent from the originating conversation, checks the agent's limits and current access, and matches both grant versions before approving. Revoking or changing the agent grant invalidates pending reviews and blocks reuse of results. Chromium verified approval and revocation at 390px and 1440px with a disposable MCP server. The fixture controller peaked at 97 MiB RSS. Nine focused checks passed on SQLite 3.37.2.

### MCP discovery and prompt inspection

Atlas follows bounded catalog pages during discovery and live tool verification. The owner can fill the published prompt arguments and preview returned text. Atlas validates field names and lengths, checks that the live argument definition still matches and keeps the existing connection credential and response limits. Nine focused tests passed. Chromium verified the real SDK prompt preview at 390px and 1440px. The controller fixture peaked at 96 MiB RSS.

### Scoped HTTP methods

Owners can configure fixed read-only GET endpoints and explicitly approved PUT, PATCH or DELETE operations. GET sends no arguments and can run in standard chat under an explicit tool grant. Other methods require durable per-call approval. Atlas binds credentials to the method and endpoint and clears them when either changes. Existing POST tools retain their prior configuration and approval flow. Chromium verified GET management and execution at 390px and 1440px. The local fixture controller peaked at 84 MiB RSS.

### Managed HTTP and executable grants

Owners can grant individual custom HTTP tools and fixed executable profiles to a managed agent. The user's personal grant and the agent's current exact grant are both required. Protected HTTP calls retain inline review, and their durable receipts suppress duplicate actions across grant revisions within a job. Executable profiles remain digest-pinned and isolated. Chromium exercised both the management control and a real sandbox invocation at 390px and 1440px. Controller process peak in the disposable fixture was 85 MiB, excluding the worker. The combined full regression suite passed 222 tests with ten opt-in live checks skipped.

### Standard skill metadata

The text package importer supports bounded Agent Skills YAML frontmatter, including multiline descriptions, license, compatibility, declared tools and version metadata. Owners can review these declarations. They never grant permissions or install dependencies. The parser rejects YAML aliases, custom tags, duplicate keys and oversized or nested metadata. Seven focused tests and eight SQLite 3.37.2 checks passed. Chromium verified import and metadata review at 390px and 1440px. The disposable controller peaked at 81 MiB RSS.

### Reusable exact MCP approvals

An owner can make a personal approval-only grant eligible for reuse after verifying the MCP tool is read-only. In chat, the requester can approve an exact call for 24 hours. The saved authorization binds the requester, exact argument digest, configured target, tool definition and both grant versions in a managed chat. An atomic dispatch reservation rechecks expiry and revocation. Owners and requesters can inspect or revoke saved approvals. High-impact calls and project-scope calls continue to require per-call review. Twenty-four focused tests and 13 focused SQLite 3.37.2 checks passed. Chromium verified reuse and revocation at 390px and 1440px, and the controller fixture peaked at 100 MiB RSS.

### Reviewed Python and shell sandboxes

The optional Python sandbox accepts a model-generated program only in personal background chat with a deployment opt-in, a user grant and inline approval of the exact source. The worker mounts only the Python runtime and fresh scratch space. A default-deny syscall policy restricts it to process-local operations. It returns bounded stdout. Ten focused tests and 16 SQLite 3.37.2 checks passed. Chromium passed the profile, grant and inline source-approval flow at 390px and 1440px. The local controller fixture peaked at 83 MiB RSS, excluding the worker. The optional shell profile also runs approved built-ins as a single network-free process. Four targeted tests, five SQLite 3.37.2 checks and Chromium at 390px and 1440px passed. The controller fixture peaked at 83 MiB RSS. Authorized sandbox stdout can also be attached directly as a bounded text download. Small PNG downloads are supported with the optional Pillow dependency. Other binary formats remain open.

### Reviewed skill scripts

ZIP packages and approved Git mirrors can include short Python and shell scripts under `scripts/`. Owners can review the exact source before enabling and granting the package. A script is exposed only when the requester explicitly selects that skill in personal background chat and holds the matching enabled sandbox grant. The exact package version and script path bind to the pending approval. Import and enablement never run a script. Twelve focused tests, 13 SQLite 3.37.2 checks and Chromium at 390px and 1440px passed. The local controller fixture peaked at 87 MiB RSS.

### MCP OAuth client credentials

Remote MCP connections can use OAuth 2.0 client credentials. Deployments pin the exact token endpoint for each resource endpoint. The controller stores client credentials encrypted with that binding and obtains a short-lived bearer per operation. It sanitizes failure details and does not persist returned tokens. The flow passed against a disposable token endpoint and MCP server. Thirteen focused tests, 14 SQLite 3.37.2 checks and Chromium at 390px and 1440px passed. The disposable controller peaked at 96 MiB RSS. Interactive browser-delegated OAuth remains open.

### Legacy MCP SSE

Atlas supports the MCP SDK's legacy SSE transport when deployment pins both the stream and a separate same-origin message endpoint. The SDK can only send one bounded session query to that approved message path. Endpoint changes invalidate the stored connection until reconfigured. Session identifiers stay out of client logs. Discovery and a real tool invocation passed against a disposable legacy server. Ten focused tests, 11 SQLite 3.37.2 checks and Chromium at 390px and 1440px passed. The fixture controller peaked at 95 MiB RSS.

### Unified capability inventory

Owners can inspect builtin, MCP, custom HTTP, sandbox and skill capabilities from one section under Integrations & Connectors. The view shows origin, scope restrictions for a selected user and project, approval mode, risk, available input schemas, connection diagnostics and recorded activity where adapters provide it. It does not disclose credentials, prompts or package contents. The owner API and Chromium at 390px and 1440px passed. The local controller fixture peaked at 91 MiB RSS.

### Skill version history

Atlas retains the four previous versions of each imported skill. Owners can preview and restore a snapshot into a new disabled version. Restoring revokes existing user grants and invalidates old managed-agent or script approvals. Deleting a skill removes its snapshots. Thirteen focused tests, nine SQLite 3.37.2 checks and Chromium at 390px and 1440px passed. The controller fixture peaked at 82 MiB RSS.

### Separate sandbox worker

Atlas can send reviewed Python, shell and approved skill source to an optional standalone worker using a pinned HTTPS endpoint and a dedicated connection credential. The worker reuses the strict sandbox limits, permits one active call, and cancels it when the controller disconnects. Switching the endpoint invalidates prior grants and approvals. Seven focused tests and eight SQLite 3.37.2 checks passed. Chromium at 390px and 1440px verified probe, grant, inline approval, authenticated download and revocation across an actual TCP connection. The combined disposable API fixture peaked at 86 MiB RSS, excluding the sandbox child and browser.

### Sandbox PNG downloads

An approved Python or skill script can attach a bounded static PNG. Atlas normalizes it and stores it through the durable artifact pipeline. Chromium at 390px and 1440px confirmed a real worker-generated PNG downloaded and decoded from chat. SQLite 3.37.2 passed ten focused checks. The disposable controller and API fixture peaked at 90 MiB RSS, excluding the worker child and browser.

### Managed reviewed sandbox grants

Owners can enable the reviewed Python or shell profile for a managed agent. The user requires a current personal grant, and selected packaged scripts also require live skill grants for both identities. Revoking and regranting a skill invalidates a waiting approval. Inline review stays mandatory in private background chat. SQLite 3.37.2 passed 14 focused checks. Chromium exercised granting, inline review, real worker dispatch and revocation at 390px and 1440px. The disposable controller peaked at 88 MiB RSS, excluding the worker child and browser.

### Inert skill assets

ZIP and pinned Git packages support small PNGs in the assets directory. Atlas normalizes them during import, keeps them disabled with the package until review, and returns attachments only within current skill grants. The owner can review files while a package is disabled. Model context receives a scoped download link. Ten skill and Git checks passed, along with SQLite 3.37.2 checks and Chromium import, review and download at 390px and 1440px. The disposable API fixture peaked at 84 MiB RSS.

### Sandbox attachment input

With owner-enabled sandbox access, users may approve reading the private message’s selected attachment, up to 16 KiB, through local or separate-worker stdin. Atlas checks conversation ownership and live permissions before dispatch. The review identifies the file and any transfer to the separate worker. Other conversation attachments and direct workspace mounts remain outside this path. Seventeen SQLite 3.37.2 checks passed. Chromium at 390px and 1440px verified upload, file-specific inline review, real separate-worker dispatch, authenticated download and revocation. The disposable API fixture peaked at 87 MiB RSS, excluding the isolated child and browser.

### Milestone 2 completion audit

The core extensible tools gate is implemented and qualified on disposable installations. The supported release scope uses schema 47 and preserves existing conversations, credentials, memories, agents, skills and pending jobs. The test suite uses deterministic inference, real local and remote-protocol MCP fixtures, and real Linux isolation. During a separate-process sandbox probe, the controller peaked at 69 MiB RSS and the worker API at 47 MiB RSS, excluding the isolated child. Chromium management and chat flows passed at 390px and 1440px. The frontend build passed with the existing Vite chunk-size warning. The full suite passed 241 cases and skipped ten requiring live opt-in, including the frozen cognition check. SQLite 3.37.2 passed 54 focused checks. The first combined run exposed test fixture logging leaking between modules. The corrected fixtures passed the full rerun.

| Requirement | Status | Evidence or remaining work |
| --- | --- | --- |
| MCP client and transports | Completed and verified | Multiple owner-configured servers, SDK negotiation, isolated stdio, Streamable HTTP and pinned legacy SSE. Disposable servers verified cancellation, reconnect, timeout and endpoint policy. |
| MCP management and capability discovery | Completed and verified | Disabled configuration imports, scoped server/tool restrictions, encrypted credentials, health and sanitized activity. Resource inspection and prompt preview support bounded pagination and arguments. Model context receives up to four relevant granted tools. |
| MCP authentication | Implemented but awaiting live qualification | Dedicated headers, local environment credentials and OAuth2 Client Credentials work with disposable servers. Interactive delegated OAuth is explicitly deferred until the per-user consent, token refresh, revocation and provider-registration lifecycle can be qualified together. |
| Built-in and extension inventory | Partially implemented | The single owner inventory covers built-ins, MCP tools, HTTP tools, skills and executables. It reports effective access, approval policy, risk, schemas when available and recorded health or activity. Per-tool telemetry remains limited where an adapter has no activity store. |
| Owner custom tools | Completed and verified | Exact-destination HTTP GET, POST and explicitly deployment-approved PUT, PATCH and DELETE. Configurable flat JSON request/response schemas, encrypted credentials, bounded self-contained results, pinned egress, isolated fixed Python profiles and managed grants. |
| Skill package lifecycle | Completed and verified | Disabled ZIP and pinned local Git-mirror imports, bounded YAML manifests, text references and templates, inert PNG assets, reviewed scripts, four historical versions, disabled restore, and owner-managed grants. Source fetching stays with the operator so imports cannot contact arbitrary repositories or run hooks. Tool and dependency declarations are informational. The execution worker uses a preinstalled, operator-managed runtime. |
| Skill discovery and chat usage | Completed and verified | Five bundled guides, relevance-based discovery, explicit per-message selection and scoped on-demand document reads. Imported guidance cannot expand the user's permissions. |
| Reviewed Python and restricted shell | Completed and verified | Optional Bubblewrap, seccomp, single process, isolated files, CPU, address-space, time, stdin and stdout ceilings. Both local and separate authenticated workers fail closed when isolation is unavailable. Private background chat supports reviewed source and selected, versioned skill scripts. |
| Sandbox file interchange | Partially implemented | Bounded private message attachments reach approved code on stdin. Authorized text and PNG downloads publish through durable chat artifacts. Large data interchange, package installation, multiprocess toolchains and direct workspace mounts are deferred until an isolated worker can enforce their resource and storage boundaries. |
| Risk policy and durable approvals | Completed and verified | Authorized low-risk operations can run automatically. Sensitive actions require inline approve-once or denial. Reusable grants are exact, revocable and limited to opt-in verified read-only personal MCP. Mutations retain per-operation review. Restart, cancellation, revocation and ambiguous-dispatch tests verify the lease, receipt and publication boundaries. |
| Multi-user, project and managed-agent isolation | Completed and verified | Personal and project grants are enforced at discovery and dispatch. Managed private chat intersects scoped user access with a current explicit agent grant. Current access is checked for approval, checkpoint replay and publication. |
| Hosted rollout and production load | Implemented but awaiting live qualification | Disposable TCP servers and real local worker processes were exercised. External credential and 1 GB VPS qualification require a separately authorized live deployment. |
| Experimental cognition | Explicitly deferred | The owner's freeze remains in effect. |

### On-demand skills

Schema 36 adds five bundled guides for documents, spreadsheets, software, research and workspace files. Owners can import disabled text-only ZIP packages, inspect the content, enable or disable packages and grant or revoke imported skills for a user or project. The assistant sees up to three matching tool descriptions and requests the guide and individual supporting files when needed. Skill contents are untrusted data and cannot add permissions. Guarded results use the existing checkpoint and publication checks. Standard chat also supports a per-message skill picker. The current grant and scope are rechecked when a queued request runs. The suite passed 210 tests with ten opt-in live checks skipped. SQLite 3.37.2 passed 16 focused checks. Chromium verified the picker in background chat at 390px and interactive chat at 1440px. This checkpoint preceded the reviewed sandbox and script support described above.

Chromium passed owner ZIP import, enable, grant and revoke at 390px and 1440px. Scoped catalog tests cover user grants, project membership removal, on-demand reference loading and rejection of unsafe archive entries. The full suite passed 205 checks and skipped ten opt-in live tests. SQLite 3.37.2 passed 19 focused checks. The production build passed with the existing Vite chunk-size warning.

### Protected custom HTTP tools

Owners can configure an exact deployment-approved POST endpoint, request and response schemas, encrypted authentication, a timeout and personal or project grants. Background chat can discover a matching tool and requests approval for that exact URL and body before dispatch. The requester can deny or approve once. Editing the tool or revoking its grant fences pending work. The executor preserves the no-repeat guarantee for an ambiguous receipt. The owner can review bounded activity without request bodies or credentials. Executable tools, general-purpose Python isolation, persistent approval grants and managed-agent custom tools remain open.

Chromium at 390px and 1440px exercised tool creation, grants, approval in chat, a real disposable endpoint call, activity, revocation and deletion. The local fixture measured about 77 MiB peak RSS before browser activity and 87 MiB after two approved runs. This measures the test controller process, including fixture code, with deterministic inference. The full suite passed 209 tests with ten opt-in live checks skipped. SQLite 3.37.2 passed 23 focused checks for custom HTTP, MCP, skills and durable execution.

### Prior execution checkpoint

**First milestone: long-running execution and task recovery.** Owners can set controller limits for time, turns, tools, input, output, retries and concurrent executions. Chat can explicitly queue a background task. It automatically queues larger PDF and Word requests with page counts and can promote an eligible first tool batch before dispatch. The SQLite queue checkpoints authorized context, turns, tool batches, approvals, document sections and generated-file source. In-chat controls pause, resume, stop or retry eligible work. Drafts stay available for download, and a completed job publishes its reply and completed files together. Clearing a chat also clears its linked task state.

Deterministic tests cover a ten-page PDF and a DOCX from the same resumed draft, durable artifacts, protected and personal writes, interrupted-provider fallback, pause and resume with an attachment, rate limits, truncation, permission revocation and installation limits. Ordinary interactive runs still surface an interruption after controller restart. Interactive ZIP, attachment copy and incremental arbitrary artifact tools have separate staging.

Validation passed with 196 offline suite cases and a separate manual-retry regression. Ten opt-in live checks were skipped. SQLite 3.37.2 passed 32 targeted cases and the same separate retry regression. The production frontend build, seven-width Chromium dashboard sweep, and focused 390px and 1280px workflows passed. The focused checks included saving controller limits, pausing and resuming a background run, PDF download and protected approval in chat. Vite retains its main chunk size warning.

**Autonomy development is frozen.** Autonomous agents, experimental cognition, self-directed goals, motivation systems, independent research loops and proactive heartbeat are on hold until explicitly requested. Existing implementations, records, configurations and experimental functionality remain available under current policies. User-driven tasks, ordinary search and explicit schedules remain in scope.

## Chat workflow simplification

New chats open without a naming step and take a local title from the first message. The sidebar and mobile drawer handle active and archived history, search and authorized project scopes. Existing API and Discord history appears under Earlier chats. Owners of private chats can clear messages, files, run events and generated downloads while retaining the chat. Protected file reviews appear in chat and resume the active run on a valid decision. The central approval queue remains available. A dedicated grant permits new personal workspace files. The role-aware Administration menu contains installation settings.

The production dashboard returned HTTP 200 and rendered the sign-in flow at 390px and 1440px. Signed-in workflows were exercised against a disposable local installation with mocked inference and real file generation. The ordinary suite passed 187 tests with ten opt-in checks skipped. SQLite 3.37.2 passed 27 focused checks. Chromium passed the seven-width dashboard sweep and owner setup, and the 390px and 1280px chat workflows verified chat lifecycle, PDF download without review, protected review and continuation, and reconnect. Inline review waits are bounded and end if the controller restarts. Durable job recovery remains the next execution milestone.

## Implemented baseline

The navigation footer displays the running controller’s Atlas version for signed-in users, including in the collapsed sidebar and mobile navigation drawer.

| Area | Implemented baseline | Gap to the amended requirements |
| --- | --- | --- |
| Web application | FastAPI serves the responsive static client. Fresh installations support a protected owner claim, expiring sessions and single-use invitations. Existing bearers also work for browser login. | Password recovery and broader accessibility qualification. |
| Chat | Private and project chats use the existing scoped session service. Members can create named conversations, search by title or message text, page through history, rename, archive, restore and delete. The composer can search live catalogs for enabled providers. Existing API and Discord conversations retain their default history. | Live provider qualification and richer Markdown. |
| Providers | Start without keys. Operators can configure, rotate, discover, test and enable free routes in the browser. Encrypted credentials, ordering and output limits persist. Bundled endpoints are pinned. Deployment-approved custom endpoints are supported. Settings show model limits and capabilities alongside the active Atlas output cap. | Additional native adapters and gateway-specific telemetry. |
| Agent, tools and skills | Persistent scoped tone and system directives, bounded async executor, tool registry, server grants, scoped tool restrictions and execution ceilings, request replay handling, scoped files, human-reviewed writes, GitHub metadata, optional search, scoped read-only MCP tools, an on-demand skill catalog and fixed Linux diagnostics. | Protected MCP and custom capabilities, Git imports and sandbox workers. |
| Memory and files | SQLite FTS5, scoped selective recall, browser memory management and JSON archives, and personal/project workspace file management. | Larger archives and richer workspace formats. |
| Integrations | Browser-managed Discord configuration, installation controls and connection testing for public GitHub metadata and deployment-configured SearXNG. | Live Discord qualification, Telegram and broader connector management. |
| Jobs and automation | SQLite queue, interval schedules, cancellation, recovery, review waits and optional Discord notifications. A separate authenticated worker can process text statistics. The console shows job metadata. | Long-run deadlines and restart recovery qualification, then cron, timezones, worker health telemetry and richer job results. |
| Administration | Owner/admin/member/viewer roles, user provisioning, project membership, hashed member tokens, owner audit, team and project controls. | Full account/token lifecycle, usage limits and consolidated security/approval management. |
| Operations | Health endpoint, seven-day interactive request metrics, request outcomes and durations, cooldown state and uptime. | Resource telemetry, live redacted logs, token/cost accounting, configuration portability, backup/restore and service controls. |

## Member chat provider selection

Writable members can use the composer’s **Inference route** picker in default chats and shared conversations made by someone else. The selected route applies to the sender’s runs while the chat is open. A managed agent exposes only the enabled routes in its configured chain. Creator-controlled conversation defaults and administrative provider settings retain their existing authorization.

**Browse models** shows searchable catalogs for enabled providers, including OpenRouter free IDs and active AI Horde chat models on unpinned deployments. Exact-model providers and managed agents keep their approved choices. Catalog failures display per provider and keep its configured route in the picker. Provider catalog data in automated checks comes from fixtures.

The production build, 164 backend tests and 31 focused SQLite 3.37.2 checks passed. Chromium checked the catalog at seven widths from 360px to 1920px and verified a regular member’s shared-chat selection at 390px. Nine live inference tests were skipped because they require explicit opt-in. The existing Vite main-chunk size warning remains.

## AI Horde provider

AI Horde appears in Model Providers by default and remains disabled until an owner or administrator enables it. The Model dropdown loads active chat models automatically on open and supports refresh and manual entry on unpinned installations. OpenRouter’s dropdown does the same for eligible free routes. Fixed integrations show the deployment-approved model. Providers that require a key load their catalog once the key is saved. The adapter polls the official native chat queue, returns completed text, and participates in fallback and cancellation. Generation, fallback and cancellation were verified with mocked upstream responses. Image routing excludes AI Horde and completed replies arrive together.

AI Horde model changes reuse the existing key on the pinned official endpoint. Queue requests have a separate configurable 90-second deadline. Chat reports queue timeouts, unavailable workers, worker failures, empty replies and output limits using sanitized messages. The production build, 165 backend tests, 25 focused SQLite 3.37.2 checks and Chromium at seven viewport widths passed. Nine opt-in live inference tests were skipped.

The model selectors show only AI Horde models with active chat workers and display the worker count, waiting jobs and model-wide queue ETA. The public metadata check returned 15 active models with both queue estimates available. Eligibility for a particular request is still decided by AI Horde. The production build, 165 backend tests, 25 SQLite 3.37.2 tests and seven Chromium widths passed. Nine opt-in live inference tests were skipped.

The automatic selector passed the production build, 164 backend tests and Chromium at seven viewport widths. At 390px the browser verified automatic AI Horde discovery, refresh, saved selection and connection testing using provider fixtures. Nine opt-in hosted inference checks were skipped.

## Cognitive inference controls

This section records the existing experimental implementation and verification. Further work is subject to the autonomy freeze above.

Schema 31 adds native decision formatting, strict extraction, one bounded corrective attempt, fallback time allocation and per-agent route reliability. Search readiness is checked before research-dependent goal selection. The timeline exposes sanitized validation, provider and timeout diagnostics. Cognitive actions continue to recheck authorization before execution.

The ordinary suite passed 185 tests and skipped ten opt-in live cases. The production build, 32 focused SQLite 3.37.2 checks, and Chromium at seven viewport widths passed. The separate live qualification used real NVIDIA Nemotron 3.5 Lightning and SearXNG in a disposable installation. The agent independently selected an approved goal, researched it, saved a sourced note, recorded an evidence-linked lesson and selected a second goal in eight inference attempts, without a browser session. OpenRouter and AI Horde cognition were exercised with fixtures. Deployment and qualification of Blaze remain pending.

Owners can configure total output, thinking, reasoning tokens, attempt timeouts and the overall deadline for each tier and agent. NVIDIA Nemotron 3.5 Lightning’s documented maximum and default appear alongside Atlas’s actual route limit. The worker records sanitized failure reasons per attempt so a successful fallback does not hide the earlier failure. The settings use the existing per-agent JSON, with the provider caps, daily reservations and interactive preemption kept in effect.

The production build, 159 backend tests, 24 focused checks on SQLite 3.37.2, and Chromium at seven widths passed. The 390px and 1440px cases verified saved tier settings and their application to a cognitive draft request. Nine opt-in hosted checks were skipped. NVIDIA 32,768-token and Gemini reasoning requests were verified with mocked provider transport.

## Cognitive workspace approvals

An owner can authorize one workspace filename on a cognitive goal and enable drafts for its agent. The agent proposes text and waits for review. Owners compare the exact original and proposed text, approve or decline it, and view, download or remove the approved document from that agent's workspace. Schema 29 commits file changes and durable receipts together. Approvals recheck permissions and file revisions. Restart recovery and duplicate requests preserve the recorded outcome. Ordinary personal and project files use their existing approval path.

The production build, 149 backend tests, 24 SQLite 3.37.2 checks, all seven Chromium widths, and focused chat and approval checks passed. The browser exercised drafting, approval and download at 390 and 1440 px. The database tests also forced a receipt write failure and verified that the file mutation rolled back. Nine opt-in hosted checks were skipped.

## Persistent cognitive worker

Owners can authorize an objective with a completion criterion, choose priority and dependencies, tune motivation and model routing, and activate cognition for an individual managed agent. The worker processes new owner evidence and optional scoped scheduled-job outcomes, checkpoints validated decisions, and returns to idle when it has no useful next action. It can create one subordinate goal, persist evidence, reflect, and call authorized clock and calendar tools. The dashboard shows real decisions, observations, model attempts, output-token reservations and reported input and output counts when available. Model assessments remain explicitly inferred. Owners can pause, resume, revise, disable and emergency-stop cognitive activity. An optional Discord notification sends a generic completion notice to the linked owner.

The production build, 146 backend tests, 21 focused SQLite 3.37.2 checks, and desktop and mobile chat and approval checks passed. Chromium exercised the console at all seven widths and the cognitive workflow at 390 and 1440 px. Nine opt-in hosted checks were skipped. Vite retains its existing main bundle warning.

Private experimental agents can select primary goals from approved topics, search those topics through SearXNG, and create or edit their own journal and research notes. SQLite evidence, action receipts and explicit inference labels distinguish recorded outcomes from model assessments. The dashboard shows planned wakeups, blocked providers, replans, source provenance and learned lessons. Core identity and owner-edited guidance remain under owner control. Direct page fetching, arbitrary external tools and writes, broader environmental events, monetary estimates and target-VPS measurements remain open.

The production build, 170 backend tests, 24 focused SQLite 3.37.2 tests and Chromium at seven widths passed. Provider and search fixtures exercised the independent worker without a browser, including goal selection, research, notes, reflection, a second objective, resource limits, restart recovery and cancellation. Nine live inference checks were skipped.

## Owner-controlled agents

The owner can create, edit, duplicate, pause, resume, archive, restore, delete and publish managed agents. The directory enforces private, restricted and authenticated public visibility. The browser uses the published platform default for new private chats while existing conversations and legacy clients retain the original assistant. An agent has independent identity and shared knowledge, provider fallback, context and execution budgets, optional private notes, authorized attachment tools and a text-only recurring schedule. Activity shows running work, recent scheduled job status and output-token reservations. Existing database records are preserved by schema 27.

Validation passed with the production build, 141 backend tests with optional document libraries loaded, 16 focused checks on SQLite 3.37.2, and Chromium at 360, 390, 430, 768, 1024, 1440 and 1920 px. Managed-agent browser workflows ran at 390 and 1440 px. Focused chat and approval checks passed at 390 and 1280 px. Nine opt-in hosted checks were skipped. Vite still reports the existing main bundle size warning.

Managed chat currently uses private named threads. Event-driven and continuous autonomy, separate process sandboxing, agent workspaces and connectors, custom skills, and dollar spending limits remain open. Existing Atlas viewer permissions continue to allow discovery without chat. Hosted provider and VPS checks remain pending.

## Automatic memory and context

The first checkpoint adds local opt-in extraction, named updates and deduplication, source and retention metadata, review and recall controls, and scoped FTS5 ranking. Session chats, browser runs and new agent jobs share a context builder. The builder uses a conservative budget and compacts recent history into an extractive digest when space is limited. It retains the original transcript and job checkpoints. Eligible turns now queue in a restart-safe batch. Free-form semantic extraction, preservation of raw tool outputs and exact per-model token counts remain pending. The backend regression suite and 13 focused memory tests passed, as did the production build and Chromium at 390px and 1440px. Nine opt-in live tests were skipped.

## Durable conversation summaries

Named chats carry bounded extracts of important older turns across reloads and restarts. Schema 26 stores the source turn IDs, tool outcome labels and a cursor for incremental backfill. Summaries commit with successful replies. Edit and regenerate use a read-only earlier context and leave the current checkpoint intact. Raw tool output and persistent summaries for unnamed histories remain pending. The production build, 133 offline tests, 11 SQLite 3.37.2 checks, 15 focused checks with optional libraries, and all seven Chromium widths passed. The base suite skipped nine live provider tests and three optional-library checks. The browser cases at 390px and 1440px exercised older-decision recall and verified that the original turn remained accessible.

## Attachment sections and streamed artifacts

Atlas can search and read authorized text and source-code uploads beyond the initial excerpt. Schema 24 stores completed generated files in chunks. Tool execution can append TXT and Markdown, copy authorized text, and ZIP completed artifacts under configurable reply and installation limits. Optional libraries support local image preparation and PDF, XLSX and PPTX output. Existing download authorization and cancellation apply. The backend suite passed 126 tests with nine live and two optional checks skipped. The optional suite exercised library-generated files and image derivatives. A fixture verified a 50 MB attachment-to-artifact copy. Schema 25 adds bounded PDF, Word, spreadsheet, slide and ZIP text indexes with source locations, plus text export with provenance. FTS5 recalls relevant sections when Tools is enabled. PDF parsing is optional and isolated. OCR, layout-faithful Office conversion, and independent queued document processing remain pending.

Final milestone validation passed with 130 backend tests, 12 targeted tests with all optional document libraries, 18 targeted SQLite 3.37.2 tests, a production build and Chromium at all seven widths. The base suite skipped nine opt-in hosted and three optional-library checks. The SQLite run skipped one optional test. Desktop and mobile chat and approval regression checks passed. Hosted provider and target VPS qualification remain pending.

## Large uploads and assistant navigation

Schema 22 stores new uploads in bounded chunks and streams full downloads. The chat composer distinguishes saving an original from sending it to a model. The dashboard groups Assistant Settings and Agent Documents together, places Memory in Workspace, and moves Automations and Approvals to Workflows. Assistant Settings has separate Behavior and Tools & limits sections. The production build, 121 Python tests, 12 targeted SQLite 3.37.2 tests, all seven Chromium widths, and the focused chat and approvals checks passed. Nine opt-in live tests were skipped. A loopback HTTP round trip through Uvicorn returned all 50,000,000 bytes with a matching SHA-256 digest. Production proxy limits remain unverified.

## Agent documents and generated chat files

Agent Documents is an owner-only library for six protected Markdown files and optional custom context. Chat accepts text, source code, CSV, JSON, PNG and JPEG uploads up to 50 MB, including the first attachment in a conversation. With tools and the effective file grant enabled, browser runs can attach TXT, Markdown, CSV, JSON and DOCX files. The files are saved with the reply and access is checked again on download. Schema 21 adds two tables. Document delivery to messaging channels remains pending. The production build, 119 Python tests, 18 targeted SQLite 3.37.2 tests, and all seven Chromium widths passed. The focused browser checks covered chat and approvals at 390px and 1280px, and the new library and Word download at 390px and 1440px. Nine opt-in live tests were skipped.

## Provider model capabilities

Model Providers shows the documented Gemini input and output limits, Groq context and output limits, and NVIDIA model context limit. It also shows published image, tool calling and streaming support for the pinned routes. On-demand OpenRouter discovery can supply limits for individual free models. Its automatic free route varies by request. Atlas's configured output cap is shown separately. Catalog data and model documentation are advisory. The production build, 117 Python tests, 13 targeted tests on SQLite 3.37.2, and seven Chromium viewports from 360px to 1920px passed. Focused chat and approval checks passed at 390px and 1280px. Browser checks used provider fixtures. Nine opt-in live tests were skipped. Vite continues to warn about the main chunk size.

## Provider sampling

Owners and admins can set or reset temperature and top-p on the approved Gemini and Groq routes. The controller validates values, stores them by exact route, and passes them to compatible requests and streams for that route. Unsupported routes retain their provider defaults. Each fallback uses its own settings. The production build, 117 Python tests and all seven Chromium viewport checks passed. Nine opt-in tests were skipped. Six targeted tests passed on SQLite 3.37.2. Fixture verification covered request fields, fallback isolation, persistence and clearing to restore defaults. Live sampling requests were outside this test run.

## Scoped assistant identity

Agents renders and exports `IDENTITY.md` from the effective name and purpose and `SOUL.md` from the effective tone and Markdown directives. Web chat, Discord, scoped API sessions and new agent jobs answer common standalone introductions with the saved assistant name, without provider inference. Other scoped provider requests include the two documents in system context. The browser shows the same scoped name. Earlier replies and resumed job checkpoints are retained. Stateless chat remains caller-controlled.

The production build, 117 Python tests, 36 targeted SQLite 3.37.2 tests, all seven Chromium viewports, and focused desktop and mobile chat and approval checks passed. The 390px and 1440px checks verified Markdown downloads, the local reply and persistence after reload. Nine opt-in live tests were skipped. Direct introductions are deterministic for the supported standalone phrases. Other answers depend on the provider following the instruction. Live hosted inference and Discord were outside this verification run.

## Chat interface refinement

The dashboard uses a simpler navigation rail and warm neutral default palette. Chat has a single thread title, unframed assistant replies, an expanding composer, and a clear mobile drawer. Appearance controls live in Account settings. The public ChatGPT and Duck.ai start screens were reviewed alongside the Atlas fixture interface. The TypeScript/Vite build, all seven Chromium viewport checks, and focused desktop and mobile chat and approvals checks passed. Python reported 116 passed and nine opt-in tests skipped.

## Discord account linking

Existing accounts can link a Discord ID using a 10-minute, single-use code redeemed from that ID with `/atlas_link` in a bot DM. Atlas stores the code hash and keeps previous mappings. Account holders can disconnect and authorized operators can revoke links. Live Discord gateway and command delivery remain unverified. The production build, 116 Python tests and the seven-viewport Chromium sweep passed. Nine opt-in provider tests were skipped. Three targeted link and migration tests also passed on SQLite 3.37.2.

## Discord message modes

Discord can accept ordinary text DMs and mentions in linked project channels when an owner or administrator enables them. Mapped roles and project access still apply. Guild answers are delivered by DM. Natural messages support text, and tools and jobs remain slash-command features. Live Discord delivery is pending. The production build passed, along with 114 Python tests and all seven Chromium viewports. Nine opt-in provider tests were skipped. Eleven targeted tests also passed on SQLite 3.37.2. Mode selection and reset were exercised at 390px and 1280px against a Discord fixture.

## Production stabilization

Schema 16 upgrades legacy chat run defaults. The installation and update script targets systemd with one loopback controller and keeps a root-only pre-update backup. The Discord dashboard reports dependency and connection failures with bounded automatic retries. The full API suite passed with 112 tests and nine live tests skipped, on standard Python 3.12 and with a Python 3.13 runtime linked against SQLite 3.37.2 with JSON1 and FTS5. The targeted suite passed with SQLite 3.51.1. A legacy database written on 3.51.1 migrated and accepted a chat run on 3.37.2. An isolated Cloud run became healthy in 0.91 seconds and used about 55 MiB RSS after two idle seconds. VPS measurements, live systemd cutover, Discord gateway qualification and a full security audit remain open.

The frontend type check and clean Vite build passed. Chromium passed all seven viewport sizes, including the Markdown table, clipboard and raw HTML checks, and the focused desktop and mobile chat and approval suites passed. The build still warns that the primary JavaScript chunk exceeds 500 KiB before gzip. The installer preflight and build commands passed in Cloud; the container does not run systemd.

## SearXNG integration verification

Managed chats now offer SearXNG search when the owner grants it and the installation permits it. The connector accepts a bare origin, skips malformed search hits, and reports actionable failures to the integration test, the chat tool, and cognitive activity. The production build, 174 Python tests, 22 SQLite 3.37.2 tests and Chromium at seven viewport widths passed. Browser checks at 390px and 1440px used search fixtures. Nine opt-in hosted inference tests were skipped. Production connector qualification remains pending.

The production build passed. The Python suite reported 110 passed and nine opt-in tests skipped. The new coverage verifies role checks, tool withdrawal and restoration, missing configuration, rate limits and malformed upstream responses. A loopback HTTP fixture verified the real request path. Chromium passed all seven viewports, with SearXNG test, disable, reload and restore at 390px and 1440px. A live SearXNG deployment remains unverified.

## GitHub integration verification

The production build passed. The Python suite reported 109 passed and nine skipped. The integration regression covers role restrictions, tool withdrawal and restoration, rate limits and sanitized upstream errors. A disposable controller successfully tested the live anonymous GitHub API. The seven-width Chromium sweep passed. The GitHub connection test, disable, reload and restore flows passed at 390px and 1440px with fixture transport.

## ClawUI cutover verification

The TypeScript/Vite build and all 108 offline tests passed. Nine hosted-provider tests require explicit opt-in and were skipped. Chromium passed at 360, 390, 430, 768, 1024, 1440 and 1920 pixels with the real Atlas HTTP APIs and fixture inference. The sweep covered owner setup, invitations, role-gated settings, provider and routing controls, Discord management, conversation and attachment controls, workspace files, memory, schedules and runtime records. It tracked browser console errors and unexpected HTTP failures. Screenshots were captured for access, conversations, and management views. The desktop and mobile focused suites verified appearance persistence, navigation, recovered SSE cursors, edit and resend, regeneration, stop, archive and deletion. A separate desktop/mobile approval suite verified approval, rejection and cross-account denial.

The build works with one FastAPI process and SQLite. The original ClawUI build emitted approximately 768 KiB, including multiple language font subsets. Live Discord delivery, real hosted streaming and vision, detailed telemetry, independently provisioned agents and configurable worker heartbeats remain outside this cutover.

## Verification baseline

At the v0.7 release, 61 tests passed including opt-in free-provider checks. Chrome checks exercised login, member creation and role changes, project membership, provider order, job and audit views, mobile layout and logout on a temporary database. The local service returned healthy after restart. These are historical release results.

A separate worker process was exercised over loopback. Live Discord delivery, live SearXNG search, deployment on a separate worker VPS and sustained performance on a 1 GB VPS still need deployment evidence. Existing startup and recovery instructions are in the [README](README.md). For a fresh installation, the installer supplies the private claim code. Remote browser access requires HTTPS. Restoring browser-managed credentials requires both the database and its installation key.


Chrome exercised desktop owner claim, saving and testing a free NVIDIA route, issuing an invitation, mobile member acceptance, keyboard submission, live chat, reload, sign-out, invalid-login feedback and sign-in. A controller started on the existing installation, returned healthy, accepted the original owner bearer and reported both enabled free routes.

The offline suite passed 58 tests, including a schema 6 upgrade with a pre-existing member credential, private history and routing preference. Six opt-in tests were skipped in that run. An earlier full run passed all 63 then-existing tests with live inference enabled, including independent NVIDIA and OpenRouter checks. The final browser authentication and migration test module also passed separately.


## Historical v0.8.1 verification

- Offline suite reported **62 passed and 6 live checks skipped**. Coverage includes private isolation, project membership and revocation, creator-only changes, pagination, restart persistence, transcript deletion and archiving during inference.
- Chrome exercised desktop and mobile named conversations, keyboard submission, a live free NVIDIA reply, reload and sign-in, title search, archive, older-message pagination and deletion on a temporary database. The local controller restarted on the existing installation, reported v0.8.1 and healthy status, required authentication and accepted the existing owner bearer.
- Full live-provider suite evidence is from v0.8.0. Provider inventory, eligibility and rate limits can change. Starlette's TestClient HTTPX deprecation and Discord's Python `audioop` deprecation appeared in the test output.


## v0.9.0 conversation verification

- The offline suite covered real SSE framing through HTTPX mock transports, interruption after partial output, explicit fallback, cursor replay, cancellation, project membership revocation, private run and attachment isolation, attachment validation, streamed tool calls, approval and job activity, and schema 8 upgrade preservation.
- Chromium exercised conversation creation and search, keyboard send, rendered Markdown, edit and resend, regeneration, reload during a live run, Stop, attachment upload, route selection, sidebar collapse and themes on a disposable installation at 1280px and 390px.
- The complete offline suite reported **69 passed**. Eight tests require explicit live inference opt-in and were skipped, including the two new hosted streaming checks. Existing Starlette TestClient and Discord audio deprecation warnings remain.
- Conversation changes preserve previous answers and append revisions using context from before the selected turn. Attachments are limited to one per send and 16 per named conversation. Uploads can be up to 50 MB. Image inference requires a compatible route and an image up to 1 MiB. Text files above 1 MiB send a UTF-8-safe 64 KiB excerpt. Provider capability discovery, hosted image checks, and 1 GB VPS load and retention qualification remain open.
- Markdown currently covers headings, emphasis, inline code and fenced code with simple keyword highlighting. Job activity refreshes from an authenticated cursor endpoint. Run deltas use SSE and survive a browser disconnect. Controller restart marks unfinished runs interrupted and leaves their recorded events available.

Run the repeatable browser check with `python scripts/check_chat_browser.py` using Playwright, system Chromium and the project's installed `.venv`. The script starts its own temporary controller and mock provider.


## Milestone 3 development

The operator console opens in Chat with conversation switching, a live controller health indicator, and an on-demand conversation controls panel. The mobile navigation drawer supports keyboard dismissal and focus restoration. On small screens, conversation controls collapse above the transcript. Routing controls persist provider order, output limits, timeout, retry count and cooldown in SQLite. The browser can search, edit, import, and export personal, team and project memories and manage personal or project text files.

Memory archives contain up to 1,000 notes and import into the currently selected scope under existing write permissions. The workspace explorer supports existing flat UTF-8 text files up to 16 KiB. It reuses the descriptor-based workspace and checks the original content before applying edits or deletions. Migration 11 adds a trigger that keeps the memory search index current after edits.

The offline suite reported **72 passed** and eight hosted inference checks skipped. Chromium at 1280px and 390px exercised routing save and reload, memory archive round trips, workspace file management and the earlier chat regression checks.

The v0.9.2 interface gives chat the full session canvas. The page switcher searches navigation available to the signed-in role. Starter actions fill the composer for review before sending. Dark is the initial theme and an explicit theme choice persists.

v0.9.3 consolidates phone chat navigation and actions into one row. The mobile drawer includes theme, refresh, and sign-out controls.

## Stitch console checkpoint

The Stitch redesign is staged at `/dashboard/next/`. React, TypeScript, Vite, compiled Tailwind, Lucide, Geist, and JetBrains Mono build locally. The initial browser smoke passed at 360, 390, 430, 768, 1024, 1440, and 1920 pixels with mock inference. It covered token login, named chat, streaming, execution inspector, conversation search, appearance, and logout. Existing Python coverage reported 72 passing and eight skipped hosted checks. Management screens and complete visual parity remain in progress.


The staged console now includes all mapped screen routes. Existing APIs power named chat and streaming, projects, scoped text files, provider and routing configuration, memory, approval review, jobs and schedules, team invitations and roles, and available infrastructure status. Connector administration, account editing and security keys, and detailed telemetry are marked unavailable. Visual parity and legacy workflow parity are still open.


Project access management and the Infrastructure runtime records are available in the staged console. Project administrators can grant and revoke existing users' access, including for administratively manageable workspaces they have not joined. The runtime records show reported model, outcome, elapsed time, job state, and attempts. Host resource telemetry remains unavailable.


The Approvals screen now reviews live file proposals with a before-and-after panel and explicit confirmation. Browser checks verified approval, rejection, and cross-account denial. The staged console also restored the owner audit trail and administrator-created bearer members. The default dashboard remains the legacy console pending the remaining chat workflow parity checks.


The staged chat console includes saved attachment reuse, custom free OpenRouter model entry, and job activity in the execution inspector. Attachments keep their existing conversation scope. The existing server validates custom free model eligibility and filters job activity to the signed-in account and accessible projects.

The staged chat passed Chromium checks at all seven target widths for conversation reload, history navigation and highlighted code. Separate checks exercised clipboard contents, paging beyond 50 conversations, approval reload and the legacy drawer. The offline Python suite passed 72 tests with eight optional live checks skipped.

Infrastructure now displays seven UTC days of request counts, success rate, enabled routes and current cooldown count. Chromium compared all seven daily rows with the administrator API at every target width.

Scoped agent settings passed 76 offline tests across the full suite, with eight live checks skipped. Coverage includes provider payloads after restart, independent field inheritance, member/viewer denials, revocation and a populated schema-11 upgrade. Chromium exercised save/reload across seven widths and read-only project settings as a member.

Tool restrictions were verified across seven browser widths. The offline suite passed 79 tests with eight optional live checks skipped. Tests include mid-request revocation, inherited and role-based denials, and blocked file approval after a job restart.

Scoped model-turn and tool-call ceilings are available in Agents. The production build, all seven browser widths, and both desktop/mobile approval and legacy checks passed. The offline suite passed 81 tests with eight opt-in hosted checks skipped. Offline coverage includes changes during inference, permissions, project inheritance, and approval and dispatch after a waiting job restarts.

The redesigned provider dialog reports catalog metadata for approved free models. The build passed, 81 offline tests passed, nine hosted tests were skipped, and browser checks passed at all seven target widths plus the approval and legacy flows. Tests cover missing and malformed metadata, exclusion of paid models, administrator-only access and redaction of unrelated provider fields. Hosted SSE and vision checks remain unverified without explicit live opt-in.

Model Providers now shows observed provider rate limits, positive Retry-After waits and Atlas cooldowns. The build passed, 82 offline tests passed, and nine hosted checks were skipped. All seven browser widths passed, including a simulated streamed 429, and the desktop/mobile approval and legacy checks passed. Observations are per controller process and clear on restart or provider reconfiguration. Providers’ remaining account quotas and other gateway-level usage counters are still open.

Model Providers can fetch the OpenRouter account’s daily free-model request limit, usage and remaining count through the saved key. The UI shows partial or unavailable fields explicitly. The production build passed, 87 offline tests passed, nine hosted tests were skipped, and Chromium passed all seven widths plus both approval and legacy workflows. The feature uses mock gateway coverage and has no NVIDIA, credit-balance or per-minute quota integration.

Atlas can configure approved custom OpenAI-compatible routes using a dedicated credential, with discovery filtered to the deployment-approved model, connection tests and streamed chat. Arbitrary browser-entered outbound destinations and hosted testing remain outside this checkpoint. No schema change was required. The build passed, 94 offline tests passed, and Chromium passed seven widths plus the approval and legacy workflows. Nine hosted tests were skipped.

The native Ollama adapter supports installed-model discovery, route selection, NDJSON streaming, native tools, and translation of inline image attachments. Fixtures cover stream framing, fallback, saved enablement, remote alias rejection and tool-message translation. The build passed, 101 offline tests passed, and Chromium passed all seven widths plus approval and legacy checks. Nine hosted tests were skipped. Real Ollama model inference remains unverified.

Native Gemini Flash-Lite is implemented for deployments that opt in and supply a dedicated key from a free-tier project. Mock transport exercises SSE, redirects, fallback, image and tool message translation, and credential removal. The build and 104 offline tests passed. Chromium passed all seven widths plus the approval and legacy checks. Nine hosted tests were skipped. Google project billing and real Gemini inference remain unverified.

Groq Llama 3.1 8B Instant is implemented behind deployment opt-in for a dedicated Free Plan key. Mock transport verifies model discovery, streamed chat, rate-limit fallback, redirect handling and credential removal. The build passed, 106 offline tests passed, and Chromium passed seven widths plus approval and legacy checks. Nine hosted tests were skipped. Live Groq inference and billing status remain unverified.

Image-capable automatic routing uses documented support for pinned model IDs. Mock tests check text-only filtering, known-before-unknown fallback, pinned scope, and preservation of text requests. The build and 107 offline tests passed. Nine hosted tests were skipped. Chromium exercised all seven widths, route recovery on mobile, and approval and legacy flows. Hosted image inference remains unverified.

Discord administration is implemented with encrypted setup, rotation, reconnect, enable/disable and deployment reset. The offline fixture covers invalid-token recovery, authorization, redaction and restart. The build and 108 offline tests passed, nine hosted checks were skipped, and Chromium passed all seven widths plus approval and legacy flows. Live Discord gateway delivery remains unverified.
