# Atlas changelog

**Hybrid access review (67748c4)** · Manual invitations and bearer sign-in passed mobile and desktop Chromium checks. The offline viewer pairs 254 images with 250 distinct screens. Drawer selection and role checks passed. Account menu ca7f83f passed for both roles. Restricted routes a76ee59 checked separately from missing pages. Chat picker checks passed at f1563d7. Preferences and attachment removal passed. Scoped attachment selection 111b0b4 passed personal file staging and project revocation tests. Check remaining chat dialogs. See designs/hybrid/PARITY.md.

## 2026-12-14 · Hybrid history and operator workflows

- Show stopped and failed responses above the composer, including partial output and a manual draft restore when available.
- Show file selection, measured progress and listing recovery. Keep unfinished library uploads available for manual retry and warn about uncertain writes.
- Added scoped conversation search and archive views, mobile quick search and private restoration.
- Reworked memory, scheduling, invitations, team filters, service selection and controller diagnostics. Preserved the numeric interval scheduler and required invitation fields.
- Added offline comparison pairs, targeted heading checks and permission, draft and keyboard regressions. The redesign is still under review.

## 2026-12-14 · Project libraries and active chat

Moved uploads and folders into the library heading, added selection mode and grouped shared project controls. Fixed a missed file publication during reload. Active chat now labels the assistant, displays compact copy and file actions and shows the approval target and scope before confirmation.

## 2026-12-14 · Hybrid preview branch

Introduced responsive navigation and scoped chat activity, compact sign-in, per-chat drafts, assistant selection, contextual project and file navigation, document preview, personal preferences and an operator overview. Fixed stale provider selection immediately after saving. Added offline reference comparisons, long-history checks and account-role browser tests.

## Unreleased

- Redesigned chat and management content, reduced default controls, moved Memory under Assistant, grouped tool and skill choices in Chat options and linked project files to their selected scope. Added [paired visual review](docs/dashboard/phase-2/README.md).
- Added a single bounded retry for a stale SQLite snapshot on the initial schedule permission update. Claims and deliveries are never replayed by this retry.

- Replaced stacked dashboard groups with a narrow rail and one contextual panel. Unified conversation titles and bottom composers, moved personal navigation into the desktop sidebar, consolidated mobile section switching and grouped team actions. Provider editors retain endpoint details. Preserved existing routes and permissions. Fixed mobile scrolling in long file lists.

- Milestone 4 passed offline qualification on schema 57. Production rollout and live model fidelity remain unverified.

- Added scoped retry and reconnect, measured upload progress and cancellation, folder renaming, image resize and conversion, static markup downloads and formatted paginated PDF reports. Corrected stale cancelled status, same-origin image previews and active chart labels.

- Added structured reports and document retrieval, optional OCR and table extraction, scoped Office and PDF previews, image insertion, worksheet statistics, slide rendering and PDF export.

Reviewed sandbox source can read up to four explicitly listed private conversation datasets and stage four named downloads together. The existing execution grant, agent scope and read/write checks still apply. Input is capped at 256 KiB including encoding and stdout at 16 KiB. A Bubblewrap test with a fixture provider combined two files and verified both downloads.

- Added queued library operations, ordered PDF page assembly and editable copies of Word, Excel and PowerPoint files. Originals remain unchanged.

- Added scoped folders, modified dates, bulk move, copy and deletion, and bounded ZIP export and extraction in Files. Schema 57 preserves saved files and records batch receipts.

- Add artifact revision inputs, version and parent metadata, independent private and project saves and a paged file library with sequential uploads, filtering, sorting, renaming and deletion.

- Show file metadata and bounded plain-text previews in chat. Add TSV output, record-aware delimited search and numeric summaries, named worksheet and formula references, presentation ordering, page and slide lookup and multi-file retrieval.

- Add profile pictures, downloadable private data archives and resumable private-data deletion that preserves shared projects.

- Support two-party ownership transfer in Security settings. The transfer revokes both sessions and credentials, retires the deployment token and protects queued work from privilege changes.
- Restore historical migration fixtures and exclude deleted accounts from public signup capacity.

- Add optional authenticator-based sign-in, one-time recovery codes and separated account rate limits.

- Add verified, opt-in public registration with an account limit, email invitations and password-change notices.

- Configure TLS account email, verify a new email address and recover a password through a verified mailbox.

- Add user search, security filters, suspension, administrative credential revocation and single-use owner-assisted recovery links.

- Add personal profile editing, password rotation, remembered sign-in and device session management.

- Prioritize the account lifecycle and security milestone and record a source audit of existing identity and access controls.

- Read bounded static webpages from deployment-approved public HTTPS hosts in tool-enabled chat.

- Verify the updated workspace and one-time owner setup across the desktop and mobile browser suite.

- Add an optional SearXNG fallback for ordinary search with one bounded retry and sanitized connection diagnostics.

- Keep transcript position while reading during streaming and add a keyboard-accessible Jump to latest control.

- Organize Integrations into six bookmarkable sections and load owner tools only when opened.

- Consolidate role-aware navigation and make the workspace finder searchable by feature, with keyboard selection.
- Audit Atlas against a pinned official OpenClaw revision and record prioritized UX, execution and retrieval improvements.

- Approve bounded input from the current private chat attachment for reviewed local and remote sandbox execution.

- Import normalized static PNG assets in reviewed skill ZIPs and pinned Git packages, with authenticated downloads.

- Grant reviewed sandbox profiles and selected skill scripts to individual managed agents with inline review and live scope checks.

- Attach small reviewed sandbox PNG visualizations to chat without sending binary output to a model.

- Run reviewed Python, shell and skill scripts on an optional separate authenticated sandbox worker.

Added bounded skill version history with owner previews and disabled restoration.

Added an owner inventory for capability metadata, scope restrictions and adapter health.

Added legacy MCP SSE with distinct pinned stream and message endpoints.

Added endpoint-pinned OAuth client credentials for remote MCP connections.

Added import, owner review, and inline approval for bounded packaged Python and shell skill scripts.

Added direct text downloads from reviewed sandbox stdout through durable chat artifact storage.

Added a separately granted, review-only shell sandbox for single-process built-ins.

Added an opt-in, approval-bound Python sandbox with process-local syscalls and bounded stdout.

Added expiring reusable approvals for owner-enabled, exact read-only MCP calls, with user and owner revocation.

Added bounded standard Agent Skills metadata and owner review for license, version, compatibility and declared tools.

Added exact managed-agent grants for custom HTTP and approved executables, retaining approval and sandbox safeguards.

Added method-specific HTTP tool policies for read-only GET and reviewable PUT, PATCH, and DELETE.

Added bounded MCP catalog pagination and owner previews for prompts with arguments.

Added approval-only MCP tools to managed background chats with live agent-scope validation.

Added owner-controlled managed-agent grants for read-only MCP tools and skills, with version checks and the scoped chat skill picker.

Added owner-reviewed skill imports from pinned commits in approved bare Git mirrors and reference previews before activation.

Added digest-pinned, deployment-approved Python profiles with isolated execution and scoped dashboard grants.

Added approval-only MCP tool grants, live revocation checks and durable receipts for reviewed external actions.

Added explicit per-message skill selection in standard chat, with on-demand retrieval and the same scope controls as automatic discovery.

Added protected custom HTTP POST tools with owner-controlled grants, credential binding and inline approve-once review.

Added five built-in assistant guides, owner-managed text-only skill ZIP import and scoped on-demand skill retrieval.

Added durable, versioned tool reviews, lease-fenced receipts and guarded checkpoint replay. Added optional owner-managed MCP connections with scoped read-only tools over Streamable HTTP and sandboxed stdio.

Added owner-controlled execution ceilings, checkpointed background chat tasks, paused approval deadlines, and restart-safe generation of PDF and Word from the same saved source.

Added first-batch background promotion, durable artifact sources and draft downloads, bounded inference retries, and last-attempt model diagnostics.

The web console now starts a titled chat on first send, moves searchable history to the sidebar and mobile drawer, and supports clearing private history. Protected file reviews can resume an active chat. A separate owner-controlled grant permits new personal workspace files.

Added provider-aware cognitive output validation, bounded corrections, fallback deadlines, search readiness and per-route action reliability.

Fixed SearXNG availability in tool-enabled managed chats and improved connection, output and engine failure messages.

Show the running Atlas version in the navigation footer.

Added private experimental goal selection, approved-topic research, independent workspace notes, evidence-linked lessons, stagnation handling and durable failure recovery.

Show online chat workers, queued jobs and queue ETA for active AI Horde models in chat and provider settings.

Kept the encrypted AI Horde key when switching models on the official endpoint. Added a separate queue deadline, retryable status polling and specific chat failure messages.

Replaced the provider setup model field with a dropdown that loads each supported provider’s live catalog on open and allows a manual refresh.

Added a searchable live model browser in chat with approved OpenRouter and AI Horde alternates and catalog availability for fixed routes.

Let regular members choose an enabled provider for chat runs in default, shared and managed conversations.

Made AI Horde visible by default in Model Providers, with dashboard model and API key setup.

Added the opt-in AI Horde provider with chat model discovery, encrypted credentials, queued replies, cancellation and fallback.

Added per-agent cognitive tier output and reasoning budgets, separate attempt and overall timeouts, and sanitized inference failure details.

Added owner-reviewed cognitive workspace drafts, agent-scoped text documents and durable, idempotent approval receipts.

Added a persistent owner-controlled cognitive worker, durable goals and checkpoints, scoped evidence and learned profiles, tiered provider routing, and a dashboard with real activity and emergency stop.

Added an owner-controlled agent registry with publishing and grants, authenticated discovery, private agent conversations and notes, owner-configured model routing and limits, and isolated recurring runs. Schema 27 retains the original assistant and existing histories.

Added durable, source-linked conversation summaries and revision-safe recall for named chats.

Added persistent PDF, Office and ZIP text indexes, scoped document context retrieval and restart-safe memory extraction batches.

Added scoped attachment section tools, optional image preparation and rich output, and streamed incremental artifact generation.

Added opt-in local automatic memory, scoped recall controls, expiry and bounded extractive context compaction.

Raised conversation uploads to 50 MB with bounded storage and inference input. Simplified Assistant navigation and separated behavior from tools and limits.

Added the owner-only Agent Documents library, attachment upload from empty chat, and downloadable files generated by chat tools.

Added scoped IDENTITY.md and SOUL.md downloads and made Atlas answer direct introduction questions from the configured assistant name.

Added documented model limits and capabilities to provider settings, alongside the active Atlas output cap.

Added optional temperature and top-p controls for approved Gemini and Groq routes.

Added scoped assistant names and purposes shared by conversations and background jobs.

Simplified the dashboard shell and chat. The default palette uses warm neutral surfaces. Threads show one title, assistant replies sit directly on the reading surface, and duplicate theme controls moved out of the header. Fixed a mobile backdrop that dimmed chat while the navigation drawer was closed.

Added verified Discord linking for existing accounts, self-service disconnect and administrative revocation.

Added opt-in Discord text DMs and linked project channel mentions with private replies.

Fixed chat-run defaults on Ubuntu 22.04 SQLite and added a data-preserving schema 16 upgrade with startup checks.

Added a systemd installer and staged updater with a pre-update state backup and documented rollback.

Added sanitized Discord connection diagnostics, optional dependency guidance and bounded reconnect attempts.

Added responsive Markdown tables and copy for whole assistant responses.

Added dashboard controls and a connection test for deployment-configured SearXNG search.

Added owner controls for the public GitHub metadata tool and an owner/admin connection test.

Adopted the ClawUI-based Atlas shell, palette and mode preferences, sign-in layout and chat styling. Atlas API-backed views now share one navigation system, with on-demand code loading for secondary views.

Retired the legacy static browser client and redirected its entry URL. The application serves the built console and bundled third-party licence from FastAPI.

Added browser-managed Discord setup, encrypted token rotation, reconnect and deployment reset.

Added image-aware route selection and actionable feedback for incompatible pinned models.

Added opt-in Groq Llama 3.1 8B Instant with discovery, connection tests, encrypted credentials and streamed chat.

Added opt-in native Gemini Flash-Lite discovery, credentials and SSE chat through the pinned Gemini API.

Added native loopback Ollama discovery, connection tests and NDJSON chat, with dashboard enablement and routing.

Added deployment-approved custom OpenAI-compatible routes with dedicated encrypted keys, browser lifecycle controls and the existing streaming router.

Added on-demand OpenRouter account-wide daily free request counters in Model Providers.

Added a provider rate-limit panel with observed model, Retry-After wait and Atlas cooldown.

Added provider-catalog capability visibility and opt-in hosted SSE and image checks.

Added scoped model-turn and tool-call ceilings for chats and agent jobs, including persisted counters on resume and a schema-14 migration.

Added installation, project and personal tool restrictions, with live execution checks and approval-time enforcement. The additive schema-13 migration starts with no restrictions.

Added persistent tone and system directives for private and project conversations, per-field inheritance in Agents, and an additive schema-12 migration.

FastAPI serves the built Stitch console at /dashboard/, with direct legacy access and a source-only fallback. Infrastructure displays seven days of recorded request activity. The chat supports paginated history, reloadable conversation and approval links, and highlighted, copyable code blocks. Mobile legacy dialogs regain keyboard priority over the navigation drawer.

## Unreleased

- Documented permanent development, validation, handoff, and Git publication rules for Atlas.

## v0.9.3

- Fixed clipped mobile drawer labels, consolidated the mobile chat header, and streamlined the composer send action.

## v0.9.2

- Reworked the session canvas, composer, empty state and console palette. Moved conversation controls to the toolbar and added keyboard page navigation.

## v0.9.1

- Introduced a chat-first operator console with a conversation inspector, controller health, and mobile drawer navigation.
- Added scoped memory editing and JSON archives, workspace file management, and persisted provider routing policy.

## v0.9.0

- Added streamed conversation runs with authenticated replay, cancellation, edit and resend, and regeneration.
- Added transcript search, per-conversation free-route selection, attachments, and tool, approval, and job activity.
- Added light and dark themes, collapsible navigation, and basic Markdown and code rendering.

## v0.8.1

- Added named private and project conversations with search, pagination, rename, archive, restore, and deletion.

## v0.8.0

- Added browser-based owner setup, invitations, account login, and free-provider configuration.


## Stitch preview

- Added project membership management and authorized request and job records to the staged React console.


- Added run-scoped file approval review, a redesigned Account screen, owner audit records, and bearer member creation to the Stitch preview.


- Restored chat attachment reuse, custom free OpenRouter model selection, and scoped job activity in the Stitch execution inspector.
