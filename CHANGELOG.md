# Atlas changelog

## Unreleased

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
