# Atlas development roadmap

The original seven milestones delivered the v0.7 foundation and administrative console. The following milestones extend that running system. Web setup, member chat and provider management are the first implementation milestone after the foundation. Each subsequent milestone ships its backend and browser controls together.

## 1. First-run setup, authentication, basic chat and providers

Shipped in v0.8.0. See the [verification record](PROJECT_STATUS.md).

- Start a fresh controller without provider credentials. Add a protected browser-based owner claim, secure login/logout, invitation acceptance and a role-aware web entry point. Preserve existing tokens and the owner/admin console.
- Deliver a responsive chat shell with persistent private and authorized project history. Add basic provider management with encrypted key entry, base URL, model selection, discovery or manual entry, connectivity test, enablement and persisted routing. Keep existing keys restricted to their approved free models.
- **Acceptance:** On a clean installation, an owner uses only the browser to finish setup, configure a working provider and invite a member. That member logs in, sends a message and finds the reply after reload. A second user cannot read the conversation. A second owner claim fails. An upgraded v0.7 installation retains users, histories, settings and working API clients.

## 2. Complete the conversation experience

In progress. v0.8.1 delivers named private and project conversations, title search, history pagination and the archive, restore and delete lifecycle.

- Next, deliver a durable run and attempt model with actual provider token streaming, authenticated ordered reconnect and a browser Stop action that cancels the server task. Verify shared-project subscribers, revocation, restart and explicit fallback after partial output.
- Add edit/resend and regenerate on top of run history. Preserve separate tool execution and approval records. Surface live tool, job and approval events.
- Deliver per-conversation provider/model selection constrained to eligible free routes, file and image attachments with scoped downloads, sanitized Markdown, highlighted code and copy actions.
- Complete light/dark themes, collapsible navigation, keyboard workflows and mobile layouts. Ship the static build with FastAPI.
- **Acceptance:** Two members follow a shared project run. A disconnect/reconnect resumes in event order. Cancellation halts generation. Editing or regenerating preserves tool and approval history. Private attachments remain inaccessible by guessing a URL. Provider fallback after partial output is visible.

## 3. Runtime settings, provider lifecycle, memory and workspace

- Complete provider CRUD, custom compatible endpoints, defaults, fallback chains, retry/time/cooldown settings and health/rate-limit views. Carry forward the original Gemini, Groq and Ollama adapter goals alongside NVIDIA NIM and OpenRouter.
- Expose the complete agent configuration and scoped overrides. Add memory CRUD and import/export for all scopes and an authorized workspace explorer with upload, download, create, edit and delete.
- **Acceptance:** Change a setting, observe its effect on a real request, reload and restart to confirm persistence. Test a disabled provider and an unavailable primary. Verify member revocation during a file operation and reject imports that would cross scope or elevate permissions.

## 4. Integrations, tools and skills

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
