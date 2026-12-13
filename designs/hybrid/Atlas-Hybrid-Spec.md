# Atlas Hybrid · Codex implementation specification

**Approved visual baseline · 13 December 2026 · Design handoff only**

[Open Hybrid in Figma](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-668) · [Read the branch snapshot](https://github.com/Tejaswa-Agarwal/Atlas-Agent/tree/80f55ab9ff49a6476858c0bc57a171b710d1aaa3/frontend/src) · [Original disposition audit](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=2-668) · [Handoff board](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11394)

Target `Tejaswa-Agarwal/Atlas-Agent`, branch `atlas-clawui`. Read-only comparison SHA `80f55ab9ff49a6476858c0bc57a171b710d1aaa3`. Check branch drift before editing. This document grants no permission to implement, push, deploy or start Milestone 5.

## 1. Decision hierarchy

1. Use the **specific current Hybrid frame** in Appendix A for composition, visible content hierarchy, grouping, geometry and action placement. Open its desktop and phone versions in both themes. Inspect the source frame, relevant child layers and rendered screenshot before touching the corresponding surface. Use page 6:668. Ignore the earlier A/B/C explorations, old PDF, plugin export, screenshots of previous releases and the old application's layout.
2. The latest compact auth and scrollable drawer override earlier patterns. [Drawer comparison](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4814) illustrates roles. Use the actual Menu and Drawer / Member frames for behavior. Use the full Automations and New chat screens for destinations. Earlier Drawer / Automations and Drawer / New chat are historical demonstrations only.
3. Use local component variants and variables for repeated details. A screen-specific override wins over a general component example. This document supplies behavior, intermediate breakpoints and proposed acceptance tolerances. Never average conflicting layouts. If a visual reference is unavailable or ambiguous, log the node ID and exact open issue, complete independent work and request the missing reference. No invented replacement UI.
4. Preserve the branch's real session, CSRF, ACL, project scope, approval and data contracts. Prototype routes, sample identities, timings, test values and colors indicating success do not authorize operations. If an illustrated action has no existing safe contract, record the gap and defer that action. Do not fabricate success, weaken security or silently change the backend. Reuse existing behavior when a frame omits a required field. Flag any visible divergence with a screenshot and reason.

Each appendix link uses the API node ID as its label. The optional JSON index is a lookup aid. Figma remains authoritative. The review launchers and mock email notifications are for testing only.

## 2. Design system

[Foundations 29:3602](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3602) · [Patterns 33:11465](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11465) · [Authentication 37:11412](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=37-11412)

Bind semantic CSS variables to the following measured Figma modes. Use Surface for page background and Text for primary button fill with Surface text. Quiet groups low-emphasis controls. Line separates neighboring content. Tint, Mint and Warm pair with Accent, Success and Warning respectively. Never communicate status by color alone.


| Role | Light | Dark |
|---|---|---|
| Surface | #FFFFFF | #161719 |
| Quiet | #F6F7F9 | #202226 |
| Text | #202127 | #F5F6FA |
| Secondary | #59616D | #B3B9C2 |
| Line | #DFE3E8 | #393D44 |
| Accent | #A73831 | #FF9D92 |
| Tint | #FFEAE7 | #432E2F |
| Success | #14694F | #83D9B9 |
| Mint | #E5F5ED | #1A382E |
| Warning | #884903 | #FFC983 |
| Warm | #FFF2DB | #402F20 |


| Instrument Sans | Size / line height (px) | Weight |
|---|---|---|
| Atlas/Display | 32 / 44 | 600 |
| Atlas/Title | 23 / 32 | 600 |
| Atlas/Heading | 19 / 26 | 600 |
| Atlas/Label | 16 / 22 | 600 |
| Atlas/Body | 16 / 22 | 400 |
| Atlas/Detail | 14 / 20 | 400 |
| Atlas/Caption | 13 / 18 | 600 |

Spacing variables in px — **4, 8, 12, 16, 20, 24, 32, 40, 44, 46, 48, 64**. Keep exact exceptions such as 18 px phone gutters. Use border-box sizing. Retain Atlas's coral terminal mark from the current asset. Use existing Lucide icons, typically 18–20 px on 44–46 px targets. Load Instrument Sans locally with 400 and 600 weights. The inspected package includes Geist, so account for the new local font in build and license checks. Keep mono for code. Preserve system/light/dark mode and existing Ember, Slate and Paper preferences and persistence. The exported semantic values are the approved default pair. Do not invent new alternate palettes or erase user preferences.

### Reusable controls

- Buttons and inputs use 46 px base height, 10 px radius and 12 px minimum inline padding. Screen-level chat controls use 44 px height and 11 px radius. Visible focus, accessible names and native keyboard activation are required. Preserve width while pending. Prevent duplicate submissions. Icon-only actions need tooltips on desktop and accessible labels everywhere.
- Inputs always have associated labels. Put errors beside the relevant control and announce failures. Selectors open a listbox or mobile sheet on demand and return focus on close. Use menus for low-frequency choices only. Keep common actions visible.
- Rows expose primary label, optional secondary text and direct actions. Tables retain headings on desktop and become labeled stacked rows on phones. Reuse the same record and selection state across widths. Avoid turning an entire row into a button around nested links.
- Dialogs constrain width to the available viewport. Focus the first safe control, trap focus, support Escape and restore focus. Destructive actions name the object, scope and consequence. Use explicit confirmation. Never equate dismissing a request with approval.
- Loading reserves space, empty states offer a relevant action, and failed actions preserve input. Notifications should be dismissible, non-blocking and announced without moving focus. Use auto layout behavior equivalent to flex or grid. Component master widths in Appendix B are specimen sizes, never forced minimum widths.

## 3. Shell and responsive contract

| Layout | Behavior |
|---|---|
| 1440 × 920 desktop | Fixed 64 px rail, then independent 244 px local panel at x=64. Chat reading column x=508, width 730. Core work surfaces begin x=368 and use up to 996 px. Most detail forms start x=418 and span 728 px. Follow exact per-frame geometry. |
| 1200 px and above | Preserve rail. Fit local navigation and reading column separately. With preview open at 1440, panel x=965, width 475, composer x=340, width 590. Collapse history first if necessary. |
| 768–1199 px | Retain rail, collapse secondary navigation into an overlay first, center the readable column, stack settings and routing sections below 680 px available content width. Use dismissible overlay previews. |
| 390 × 844 phone | Header 66 px. Main content x=18, width 354. One menu trigger. Phone-specific grouped lists, inline labels, direct taps, selection bar and full-screen document preview. |
| 320–767 px | Use safe-area insets and dynamic viewport height. Shrink fluid widths and wrap content before clipping. At narrow widths move secondary composer choices to a second line, keep attach/send visible. Never shrink tap targets. Allow local scrolling for code or wide data. |

### Approved drawer

Open from the left over the current screen. At 390 px the panel is 310 px, with an 80 px exposed scrim in black at 39% opacity. Use a width capped at 310 px and leave at least 44 px dismissible at narrower sizes. Do not replace the current route on opening. Lock underlying scroll and interaction. Close by X, outside tap, Escape or system back. Return focus and preserve draft, viewport and scroll position.

- Brand and close sit above New chat, Search chats, Projects, Files and Automations, starting at y=70 with 46 px rows. Rows inset 10 px, icons aligned left with 14 px gap. Only the current item gets the subtle 10 px radius fill. No repeated cards or duplicate History button.
- Use three grid regions — fixed actions, minmax(0, 1fr) history, pinned footer. History alone uses vertical overflow and scroll containment. At 844 px height start y=316. Owner history viewport is 330 px tall, member 376 px. Group by local date, e.g. Today, Yesterday, Previous 7 days. Test using long real fixture lists even when a Figma example has few entries. Keep archived chats and scope-aware search reachable.
- Footer divider y=646 for operators. Administration y=654 if authorized, Settings y=700, account menu y=755 with 66 px height. Remove the Administration row for members and viewers and return its space to history. Account stays above the safe area. On short landscape screens compact non-interactive whitespace first. If necessary make the upper region scrollable while keeping the account footer pinned.
- Desktop history collapses independently of the rail. Mobile search is a dedicated action, not a persistent extra toolbar. Opening a document is always explicit. Preserve independent conversation and document scroll positions.

## 4. Authentication exceptions and exact geometry

Use sign-in IDs 30:3602, 30:3673, 30:3638 and 30:3709 plus the closed-registration equivalents in Appendix A. Center one borderless column horizontally and vertically. Max width 360 desktop, 342 phone with 24 px side clearance at 390. When the keyboard reduces available height, scroll the form into view. Never crop submit or recovery controls.

**Sign-in positions relative to the form** — 34 px mark at y=0, title y=48, username input y=124, password y=207, utility line y=254, Sign in y=304, optional Create account link y=357 and Other sign-in options y=401 when enabled. Total height 445 enabled or 401 closed. Password field radius 9, trailing reveal button 44 × 44. Remember me uses a 16 px square within a 150 × 46 px label target. Forgot password is right aligned on the same line. No permanent method picker, invitation row, welcome paragraph or checkbox divider.

- Default password masked and Remember me unchecked. Toggle each field independently, preserve focus and selection, announce Show/Hide password and reset visibility on exit. Keep current autocomplete behavior, password manager compatibility and validation. Never persist raw credentials.
- Registration link only when the actual public registration flag permits. Other options exposes bearer login and manual invitation code. Invitation URLs open acceptance directly. Preserve owner claim only on unclaimed installations. Do not introduce a role selector.
- Preserve the existing access.tsx state precedence and browser routes. Login posts to browser/login. Show a challenge only on the server's factor-required response. Preserve the existing factor field for authenticator and recovery codes. Retain remember semantics for the whole sign-in. Never bypass a factor or create an extra endpoint to imitate the prototype.
- Public signup is email-first via browser/register-request. After an enrollment link, browser/register requires the enrollment code and display name as well as account fields. Use the compact registration family for these steps. Do not send a combined prototype form as a substitute. Keep verification via browser/verify-email and require the real code. Only offer resend when supported.
- Forgot password uses browser/forgot-password with a non-enumerating response. Preserve owner-assisted recovery when email is unavailable. Reset uses browser/reset with the actual link code, match confirmation, and enforce the branch rules including 12–256 for a new reset password. Clear consumed URL state. Code expiry, mismatches and invalid links must remain recoverable. Do not implement simulated timed email overlays or hard-coded codes.

## 5. Navigation, access and migration

Route around Chat, Projects, Files and Automations. Put account and personal settings at the bottom. Providers lives within Administration. Keep the command palette role-filtered. Preserve deep links, refresh, browser back and existing hash routing. Never derive authorization from the selected prototype role.

| Role | Visible destinations | Enforcement |
|---|---|---|
| Viewer | Authorized workspace and personal views | Treat mutations as unavailable unless explicitly granted. No operator routes. |
| Member | Workspace, granted assistants and personal settings | Apply project membership, tool policy, ownership and per-action permissions. No Administration. |
| Admin | Member surfaces plus Providers, permitted service connections, Team and System | Suppress owner-only destinations and actions even inside visible sections. |
| Owner | Operator views plus managed assistants, identity documents, MCP, skills, HTTP, sandbox and capability inventory | Keep owner transfer, controller settings, credentials and publication guarded. Cognition remains explicit owner search/direct entry only. |

Do not prefetch restricted data. Enforce guards on deep links, palette results, cached records, drawers, detail panes and every request. Clear inaccessible content on revocation or sign-out. Show Access denied without exposing the previous resource. Retain the server as authority for all roles.

### Existing feature → target experience

Paths below are relative to `frontend/src/`. Confirm exact exports and routes at implementation time. Preserve the original data layer.

| Existing module / route | Required change | Preserve |
|---|---|---|
| main.tsx, shell.tsx, navigation.ts | Replace competing navigation groups with rail, local panel and approved drawer. Eliminate duplicate mobile history controls. | Deep links, command search, installation info in diagnostics, role filters |
| access.tsx, api.ts | Compact access flows and policy-driven links. Remove large method and Remember rows. | Session bootstrap, setup, claim, invite, token login, CSRF, factor and reset semantics |
| chat.tsx, chat-history.tsx, chat | Bring selectors and direct actions to composer. Hide permanent execution panel. Move run details to the relevant response. | Streaming, stop, edit/resend, copy, regenerate, attachments, archive, pagination, scoping |
| operations.tsx, tools | Remove Approvals from ordinary navigation. Redirect legacy tools entry to authorized pending review. Use inline request plus pending indicator. | Review of exact call or change, before/after, denial, reusable grants and revocation |
| managed-agents.tsx, agent-directory | Fold directory into assistant selector. Keep capabilities in details. | Start chat with an available assistant, visibility, private and restricted access |
| agents.tsx, agents | Personal behavior under Settings. Keep advanced directives and effective limits contextual. | Private overrides, installation defaults, server-enforced restrictions |
| operations.tsx, memory | Remove global Memory destination. Personal settings → Memory. Keep team knowledge separate. | Scope, search, pagination, import/export and confirmed deletion |
| management.tsx, projects | Project entry opens shared conversations, scoped files and allowed access actions. Drop empty side panels. | Creation, filtering, membership, permissions and paging |
| management.tsx, files | Scope, folder strip, search, sort, upload and download are direct. Selection exposes eligible transformations. | Folders, preview fallback, rename, deletion, text import, ZIP, image, PDF and slide tasks |
| operations.tsx, automations | Promote to workspace. Keep schedules and job queue distinct. | Background execution, scheduling, stop, cancel, history and review |
| account.tsx, account, clawui/theme.ts | Group profile, account, appearance, security, devices, connected accounts and privacy. | Licenses, personal Discord, export, ownership and deletion restrictions |
| managed-agents.tsx, agent-documents.tsx | Administration → Assistants → identity, publication, routes, activity, grants and limits. | Required document and original assistant protections |
| management.tsx, providers | Administration → Providers. Explicit primary and fallback order, credentials, model capabilities, sampling, limits and testing. | Saved credentials, quotas, cooldowns and existing provider restrictions |
| operations.tsx, integrations | Separate personal links from workspace connectors and service configuration. | Existing section visibility and endpoint restrictions |
| mcp-connections.tsx, skill-catalog.tsx | Tools and access → approved MCP targets and pinned skill packages. | Transport, discovery, credentials, source review, versions, scoped grants, revocation |
| http-tools.tsx, executable-profiles.tsx, capability-inventory.tsx | Group HTTP tools, executable profiles and effective access under owner controls. | Target restrictions, schema, sandbox readiness, isolation tests and history |
| operations.tsx, team | Team list → member details and policy. Keep invite direct. | Role changes, suspension, bearer members, registration policy, email relay, single-use invitations |
| operations.tsx, infrastructure | System → diagnostics, usage, records, logs and configuration restore. | Redaction, pagination, failure details and restore confirmation |
| cognition.tsx, cognition | No ordinary navigation entry, suggestions or cross-role search results. | Existing owner-only explicit search, direct route and experimental behavior |

## 6. State and interaction contracts

### Conversation lifecycle

- New chat opens an empty conversation with editable starters. Select an authorized assistant, optional model/route and scope. Never auto-send a starter. Preserve draft and attachments per conversation during switches, return and drawer use. Never leak them across accounts.
- Keep attachment, manual tools, assistant, model and send/stop in that order. Use Auto initially when permitted. Reconcile unsupported models or tools on change and explain conflicts. Matching intent or choosing a skill never grants access.
- At 1440 active chat uses x=508, y=763, 730 × 128 composer. At 390 use x=18, y=687, 354 × 128, radius 20. Bottom gap 29 px at both targets. Grow to fit input within a bounded height. Preserve a reachable send/stop button when typing. Do not apply these fixed y coordinates to other heights.
- Idle → upload validation → submit → streaming → completed, stopped, pending approval, durable background or failed. Replace Send with Stop during generation. Respect cancellation and partial output. Avoid duplicate submissions on reconnect or repeated taps. Keep scroll near the end only if the reader was already there. Provide a return-to-latest control when necessary.
- Render status and artifacts with the owning response. Active chat examples use 500 × 74 artifact and 500 × 159 approval on desktop, full 354 px mobile width. Height grows with content. Details, Deny and Approve once remain directly available. For a file write show the target, shared visibility and diff. For tools show the exact scope and sanitized arguments. Refresh stale requests, disable completed actions, and make failure recoverable. Never auto-approve, auto-replay, or broaden permissions. Only offer exact-call approval for 24 hours when the server marks the call reusable. Put revocation in Security.
- Pending indicator opens authorized requests across conversations and links to the correct message or a permitted standalone detail. Keep approvals available after route changes. Closing a drawer or dialog leaves the decision pending.
- Show a preview only on explicit request. Preserve document identity, version, source conversation, download and close. Restore reading position, keyboard focus and draft on close. Unsupported or unsafe file types get a download-only state. Render Markdown with existing sanitization and safe links.

### Projects, files and scheduled work

- Files desktop uses x=368, content width 996. Search 686 × 46 followed by sorting and selection. Folders precede the table. Mobile actions are directly reachable with a scrollable folder strip. Row opens details or preview, selection enters bulk mode, download and context controls have separate targets. Clear selection on scope change. Restrict operations to selected compatible types.
- Upload → pending → progress → saved or failed. Support cancellation, explicit retry, empty library and loading states. Avoid silent overwrite and distinguish library, conversation and project attachments. ZIP extraction, PDF assembly, image transforms and edits follow the existing file job lifecycle.
- Projects surface a relevant shared conversation with Files, Access and New chat. Show allowed rows using real membership and existing data. No hard-coded featured project, invented timestamps or fabricated activity. Confirm removal against the current project.
- Schedules show recurrence, timezone, next run and assistant. Distinguish stopping a schedule from cancelling its current run. Queue task is one-off. Restore durable progress from existing records after navigation, reconnect or refresh. No simulated transition timers. Support no jobs, partial output, failure, cancellation and pending approval.

### Settings and administration

- Settings desktop places appearance and preferences beside account and security. At 1440 account summary is x=1000, y=211, 364 × 508. On mobile group related entries vertically. Keep personal memory separate from team knowledge, require explicit import scope, and never mix profile credentials with deployment secrets.
- Security supports password changes, actual 2FA enrollment and verification, recovery codes, device revocation, sign-out everywhere and saved approval revocation. Account deletion requires eligibility and explicit confirmation. Preserve owner transfer request, recipient acceptance and blocking rules. Never hard-code a demo user role.
- Administration groups controller status, team, workspace configuration and request activity. Keep Invite teammate direct. Show only granted functions. Modal and nested return paths restore the originating record. Never expose raw tokens in screenshots, logs, the URL beyond existing link contracts, or persistent client storage.
- Assistant visibility defaults private. Keep restricted grants separate from signed-in public visibility. Editing required identity files, pausing, changing defaults or deleting agents must honor existing restrictions. Preserve fallback ordering and limits independently of visibility.
- Providers show the primary route before ordered fallbacks. Use actual model capability data, current timestamps and per-provider observations. Unknown quota is unknown, never zero. Cooldown, testing, failure, unconfigured and disabled are distinct. Match the actual retry policy. Never trigger a live provider test on render.
- Enforce approved MCP endpoints, supported transports and existing credential modes. Pinned skills require metadata, instructions, assets and version review. Installing a package is separate from granting execution. Audit HTTP and executable grants per recipient and scope, and surface unavailable sandbox workers clearly.
- Team, invitation, SMTP and diagnostics actions retain scoped controls and confirmations. Use existing one-time link handling, role boundaries and redaction. Sample charts must use real data or honest empty states.

## 7. Recommended implementation order for a separately authorized task

| Stage | Deliverable | Exit check |
|---|---|---|
| 0 | Inspect repository instructions, current branch, changes, screenshots, node access, actual API and permission matrix. Capture a baseline in a disposable controller. | Document discrepancies and preserve unrelated user work. |
| 1 | Semantic tokens, font, base components, responsive shell and history scrolling. | Compare the rail and both drawer roles at target sizes. |
| 2 | Compact access family, invitation and email transitions, factor flows. | Exercise public registration on/off, recovery, setup, bearer and invalid codes. |
| 3 | Chat, selectors, files in chat, progress, approvals, artifacts and document pane. | Complete a real fixture conversation including denial, failure and recovery. |
| 4 | Project membership, library, file actions and durable tasks. | Verify scoped access, cancellation, retry and reload. |
| 5 | Account, privacy, memory, assistant preferences and session security. | Verify account isolation and destructive confirmations. |
| 6 | Operator and owner surfaces, providers, connectors, agents, tools and diagnostics. | Prove member/viewer denial, admin limits and owner-only edits. |
| 7 | Full visual and behavior audit, regression tests and measured performance report. | Resolve deviations or provide explicit blockers and before/after evidence. |

These are proposed UI delivery stages. They do not start the project's Milestone 5. Keep the current FastAPI, SQLite, React and Vite architecture. Reuse the existing API client, upload handling, /v1/ prefix and X-Atlas-CSRF protection. Respect the single-controller deployment and approximately 1 GB host. No new permanent service, parallel polling per list row, heavyweight editor or unnecessary UI framework. Lazy-load advanced views, paginate large lists, release object URLs and abort obsolete requests.

## 8. Acceptance and evidence

The numeric tolerances below are proposed QA thresholds. They are not a license to restyle the approved design.

- Capture at native CSS viewport sizes **1440 × 920** and **390 × 844** with 100% zoom, fonts loaded, fixed fixtures and animations settled. Compare every shipped route/state to its own Figma ID in both modes. Record annotated overlays, exact reference and candidate images, browser, viewport, theme, role and any intentional exception. Mask only truly dynamic values. Proposed tolerance is 2 px for control size/alignment and 4 px for section anchors. Match token colors, font weight, wrapping, hierarchy and control order. Do not use one aggregate pixel score as proof.
- Exercise 320, 360, 390, 768, 1024, 1199, 1200 and 1440 px, landscape, virtual keyboard, long translated text, long filenames and 200% zoom. No accidental page overflow, clipped labels, overlapping actions, keyboard-covered submit button or inaccessible footer. Check Chromium desktop and Android, WebKit mobile and Firefox desktop where available. Report emulation separately from physical tests.
- Test keyboard-only navigation, focus restoration, Escape, Tab order, screen reader names, password reveal state, live regions, reduced motion and high contrast. Target WCAG 2.2 AA and 44 px phone touch areas. Check 4.5:1 normal text, 3:1 large text and meaningful control boundaries. Flag actual design conflicts instead of quietly changing the palette.
- Use isolated seeded owner, admin, member and viewer accounts, with private and shared projects. Attempt unauthorized reads and changes through real app paths. Verify server-side denial, cross-account isolation, permission loss during a request, safe caching and no secrets in client logs. Never run destructive tests against production or contact external providers from fixtures.
- Include at least 50 conversations in drawer tests. Scroll only history, confirm pinned controls and the correct active destination, then dismiss by X, scrim and Back. Check admin absence for members/viewers. Verify search, archive and scope switching without draft loss.
- Test missing relay, closed signup, expired invite, invalid recovery, 2FA fallback, password mismatches and session expiry. Then test slow stream, stop, retry, interrupted upload, job reload, unavailable model, approval deny/allow/expiry, stale shared write, rejected capability and offline recovery. A failed or cancelled operation must never present success.
- From the repo root use the locked frontend install in a clean environment and run `npm run build --prefix frontend` (the inspected build runs TypeScript checking and Vite). Discover current backend and browser tests from the checkout. Run applicable suites, add missing regression coverage and report exact commands and results. Do not claim an npm test script exists. Record before/after bundle sizes, request count, idle controller RSS, peak memory for a representative flow and any remaining regressions.
- Completion report must identify changed files, tested frame IDs, unsupported or deferred actions, evidence paths, known mismatches and security impacts. A build alone does not constitute visual acceptance. Pause before publishing, deployment, merging or unrelated feature work.

## Appendix A · Direct Figma frame index

The labels are exact node IDs. Desktop is 1440 × 920 and phone 390 × 844. A dash means no separate frame for that combination. The approval examples are named Review write, Allowed and Denied. Access begins with Sign in. Other options, Invitation code, Verification sent and Sign in closed are at the end. The index includes older review states for traceability, not duplicate production routes.

### Main screens


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Files | [6:670](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-670) | [6:1519](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-1519) | [6:962](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-962) | [6:1811](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-1811) |
| Projects | [6:1157](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-1157) | [6:2006](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-2006) | [6:1402](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-1402) | [6:2251](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-2251) |
| Settings | [16:1399](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-1399) | [16:2861](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-2861) | [16:1663](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-1663) | [16:3125](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-3125) |
| Providers | [16:1787](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-1787) | [16:3249](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-3249) | [16:2050](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-2050) | [16:3512](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-3512) |
| Administration | [16:2176](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-2176) | [16:3638](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-3638) | [16:2442](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-2442) | [16:3904](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-3904) |
| Chat | [16:2561](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-2561) | [16:4023](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-4023) | [16:2763](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-2763) | [16:4225](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=16-4225) |

### Prototype states


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Prototype / History hidden | [19:2482](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-2482) | [19:2704](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-2704) | — | — |
| Prototype / Menu | — | — | [19:2665](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-2665) | [19:2887](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-2887) |
| Prototype / Document | [19:2926](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-2926) | [19:3813](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3813) | [19:3492](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3492) | [19:4379](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-4379) |
| Prototype / Review write | [19:3059](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3059) | [19:3946](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3946) | [19:3508](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3508) | [19:4395](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-4395) |
| Prototype / Allowed | [19:3130](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3130) | [19:4017](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-4017) | [19:3549](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3549) | [19:4436](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-4436) |
| Prototype / Denied | [19:3201](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3201) | [19:4088](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-4088) | [19:3590](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-3590) | [19:4477](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-4477) |

### Drawer views


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Drawer / Member | — | — | [25:3396](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3396) | [25:3697](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3697) |
| Drawer / Search chats | — | — | [25:3397](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3397) | [25:3698](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3698) |
| Drawer / Account | — | — | [25:3398](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3398) | [25:3699](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3699) |
| Drawer / Automations | — | — | [25:3399](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3399) | [25:3700](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3700) |
| Drawer / New chat | — | — | [25:3400](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3400) | [25:3701](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3701) |

### Drawer highlights


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Drawer active / Projects | — | — | [25:3998](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-3998) | [25:4406](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4406) |
| Drawer active / Files | — | — | [25:4066](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4066) | [25:4474](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4474) |
| Drawer active / Settings | — | — | [25:4134](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4134) | [25:4542](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4542) |
| Drawer active / Administration | — | — | [25:4202](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4202) | [25:4610](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4610) |
| Drawer active / Providers | — | — | [25:4270](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4270) | [25:4678](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4678) |
| Drawer active / New chat | — | — | [25:4338](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4338) | [25:4746](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=25-4746) |

### Access


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Sign in | [30:3602](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3602) | [30:3673](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3673) | [30:3638](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3638) | [30:3709](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3709) |
| Register | [30:3744](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3744) | [30:3799](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3799) | [30:3772](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3772) | [30:3827](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3827) |
| Owner setup | [30:3854](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3854) | [30:3905](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3905) | [30:3880](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3880) | [30:3931](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3931) |
| Invitation | [30:3956](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3956) | [30:4009](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4009) | [30:3983](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3983) | [30:4036](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4036) |
| Forgot password | [30:4062](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4062) | [30:4099](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4099) | [30:4081](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4081) | [30:4118](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4118) |
| Reset link sent | [30:4136](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4136) | [30:4179](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4179) | [30:4158](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4158) | [30:4201](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4201) |
| Reset password | [30:4222](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4222) | [30:4265](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4265) | [30:4244](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4244) | [30:4287](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4287) |
| Verify email | [30:4308](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4308) | [30:4353](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4353) | [30:4331](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4331) | [30:4376](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4376) |
| Two-factor challenge | [30:4398](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4398) | [30:4435](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4435) | [30:4417](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4417) | [30:4454](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4454) |
| Recovery code | [30:4472](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4472) | [30:4509](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4509) | [30:4491](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4491) | [30:4528](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4528) |
| Token access | [30:4546](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4546) | [30:4587](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4587) | [30:4567](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4567) | [30:4608](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4608) |

### Conversation


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Conversation history | [30:4628](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4628) | [30:4731](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4731) | [30:4693](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4693) | [30:4796](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4796) |
| Archive | [30:4834](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4834) | [30:4915](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4915) | [30:4887](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4887) | [30:4968](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4968) |
| Choose assistant | [30:4996](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-4996) | [30:5087](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5087) | [30:5054](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5054) | [30:5145](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5145) |
| Assistant details | [30:5178](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5178) | [30:5263](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5263) | [30:5234](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5234) | [30:5319](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5319) |
| Choose model | [30:5348](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5348) | [30:5447](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5447) | [30:5410](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5410) | [30:5509](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5509) |
| Custom model | [30:5546](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5546) | [30:5617](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5617) | [30:5595](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5595) | [30:5666](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5666) |
| Tool preferences | [30:5688](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5688) | [30:5783](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5783) | [30:5748](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5748) | [30:5843](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5843) |
| Choose skill | [30:5878](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5878) | [30:5959](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5959) | [30:5931](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-5931) | [30:6012](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6012) |
| Attachments | [30:6040](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6040) | [30:6141](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6141) | [30:6104](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6104) | [30:6205](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6205) |
| Conversation settings | [30:6242](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6242) | [30:6355](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6355) | [30:6311](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6311) | [30:6424](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6424) |
| Delete conversation | [30:6468](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6468) | [30:6555](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6555) | [30:6525](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6525) | [30:6612](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6612) |
| Pending actions | [30:6642](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6642) | [30:6729](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6729) | [30:6698](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6698) | [30:6785](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6785) |
| Run details | [30:6816](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6816) | [30:6921](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6921) | [30:6881](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6881) | [30:6986](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-6986) |
| New chat | [30:7780](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-7780) | [30:7901](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-7901) | [30:7850](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-7850) | [30:7971](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-7971) |
| Draft with file | [30:8022](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8022) | [30:8147](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8147) | [30:8094](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8094) | [30:8219](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8219) |
| Streaming | [30:8272](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8272) | [30:8403](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8403) | [30:8347](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8347) | [30:8478](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8478) |
| Stopped | [30:8534](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8534) | [30:8665](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8665) | [30:8609](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8609) | [30:8740](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8740) |
| Background task | [30:8796](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8796) | [30:8927](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8927) | [30:8871](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-8871) | [30:9002](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9002) |
| Response error | [30:9058](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9058) | [30:9187](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9187) | [30:9132](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9132) | [30:9261](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9261) |

### Project and file workflows


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Project workspace | [30:9664](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9664) | [30:9769](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9769) | [30:9730](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9730) | [30:9835](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9835) |
| Create project | [30:9874](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9874) | [30:9953](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9953) | [30:9927](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-9927) | [30:10006](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10006) |
| Project access | [30:10032](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10032) | [30:10121](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10121) | [30:10089](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10089) | [30:10178](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10178) |
| Project member | [30:10210](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10210) | [30:10293](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10293) | [30:10264](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10264) | [30:10347](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10347) |
| Upload files | [30:10376](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10376) | [30:10468](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10468) | [30:10437](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10437) | [30:10529](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10529) |
| Upload progress | [30:10560](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10560) | [30:10652](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10652) | [30:10621](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10621) | [30:10713](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10713) |
| Upload failed | [30:10744](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10744) | [30:10826](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10826) | [30:10800](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10800) | [30:10882](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10882) |
| New folder | [30:10908](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10908) | [30:10982](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10982) | [30:10959](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-10959) | [30:11033](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11033) |
| File details | [30:11056](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11056) | [30:11166](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11166) | [30:11126](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11126) | [30:11236](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11236) |
| Rename file | [30:11276](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11276) | [30:11350](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11350) | [30:11327](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11327) | [30:11401](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11401) |
| Delete file | [30:11424](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11424) | [30:11500](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11500) | [30:11477](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11477) | [30:11553](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11553) |
| File operations | [30:11950](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-11950) | [30:12062](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12062) | [30:12020](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12020) | [30:12132](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12132) |
| Media tools | [30:12174](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12174) | [30:12274](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12274) | [30:12239](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12239) | [30:12339](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12339) |
| Text editor | [30:12374](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12374) | [30:12462](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12462) | [30:12432](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12432) | [30:12520](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12520) |
| File job | [30:12550](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12550) | [30:12648](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12648) | [30:12613](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12613) | [30:12711](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12711) |

### Automation


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Automations | [30:12746](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12746) | [30:12851](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12851) | [30:12812](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12812) | [30:12917](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12917) |
| Create schedule | [30:12956](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-12956) | [30:13051](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13051) | [30:13017](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13017) | [30:13112](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13112) |
| Schedule details | [30:13146](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13146) | [30:13247](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13247) | [30:13209](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13209) | [30:13310](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13310) |
| Queue task | [30:13348](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13348) | [30:13431](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13431) | [30:13403](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13403) | [30:13486](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13486) |
| Job details | [30:13514](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13514) | [30:13611](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13611) | [30:13576](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13576) | [30:13673](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13673) |
| Job history | [30:13708](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13708) | [30:13801](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13801) | [30:13767](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13767) | [30:13860](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-13860) |

### Personal settings


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Profile | [30:14378](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14378) | [30:14510](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14510) | [30:14474](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14474) | [30:14606](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14606) |
| Account | [30:14642](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14642) | [30:14776](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14776) | [30:14739](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14739) | [30:14873](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14873) |
| Assistant preferences | [30:14910](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-14910) | [30:15052](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15052) | [30:15011](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15011) | [30:15153](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15153) |
| Memory | [30:15194](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15194) | [30:15330](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15330) | [30:15293](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15293) | [30:15429](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15429) |
| Edit memory | [30:15466](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15466) | [30:15580](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15580) | [30:15553](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15553) | [30:15667](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15667) |
| Delete memory | [30:15694](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15694) | [30:15800](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15800) | [30:15777](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15777) | [30:15883](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15883) |
| Memory transfer | [30:15906](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15906) | [30:16028](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16028) | [30:15998](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-15998) | [30:16120](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16120) |
| Team knowledge | [30:16150](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16150) | [30:16260](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16260) | [30:16235](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16235) | [30:16345](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16345) |
| Security | [30:16370](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16370) | [30:16512](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16512) | [30:16471](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16471) | [30:16613](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16613) |
| Change password | [30:16654](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16654) | [30:16766](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16766) | [30:16740](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16740) | [30:16852](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16852) |
| Enable 2FA | [30:16878](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16878) | [30:16994](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16994) | [30:16967](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-16967) | [30:17083](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17083) |
| Recovery codes | [30:17484](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17484) | [30:17602](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17602) | [30:17573](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17573) | [30:17691](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17691) |
| Devices | [30:17720](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17720) | [30:17836](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17836) | [30:17808](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17808) | [30:17924](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17924) |
| Session details | [30:17952](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-17952) | [30:18062](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18062) | [30:18037](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18037) | [30:18147](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18147) |
| End sessions | [30:18172](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18172) | [30:18280](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18280) | [30:18257](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18257) | [30:18365](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18365) |
| Saved approvals | [30:18388](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18388) | [30:18504](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18504) | [30:18476](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18476) | [30:18592](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18592) |
| Connections | [30:18620](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18620) | [30:18732](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18732) | [30:18706](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18706) | [30:18818](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18818) |
| Link Discord | [30:18844](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18844) | [30:18960](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18960) | [30:18932](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-18932) | [30:19048](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19048) |
| Privacy and data | [30:19076](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19076) | [30:19204](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19204) | [30:19170](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19170) | [30:19298](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19298) |
| Data export | [30:19332](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19332) | [30:19436](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19436) | [30:19414](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19414) | [30:19518](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19518) |
| Transfer ownership | [30:19540](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19540) | [30:19650](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19650) | [30:19625](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19625) | [30:19735](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19735) |
| Delete account | [30:19760](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19760) | [30:19874](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19874) | [30:19847](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19847) | [30:19961](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-19961) |

### Assistants


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Assistants | [30:20362](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20362) | [30:20485](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20485) | [30:20449](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20449) | [30:20572](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20572) |
| Create assistant | [30:20608](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20608) | [30:20717](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20717) | [30:20688](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20688) | [30:20797](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20797) |
| Manage assistant | [30:20826](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20826) | [30:20965](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20965) | [30:20920](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-20920) | [30:21059](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21059) |
| Publish assistant | [30:21104](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21104) | [30:21221](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21221) | [30:21187](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21187) | [30:21304](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21304) |
| Assistant lifecycle | [30:21338](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21338) | [30:21449](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21449) | [30:21418](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21418) | [30:21529](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21529) |
| Remove assistant | [30:21560](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21560) | [30:21665](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21665) | [30:21638](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21638) | [30:21743](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21743) |
| Identity documents | [30:21770](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21770) | [30:21889](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21889) | [30:21854](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21854) | [30:21973](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-21973) |
| Identity editor | [30:22008](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22008) | [30:22113](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22113) | [30:22085](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22085) | [30:22190](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22190) |
| Installation defaults | [30:22218](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22218) | [30:22335](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22335) | [30:22301](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22301) | [30:22418](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22418) |
| Execution limits | [30:22452](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22452) | [30:22567](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22567) | [30:22534](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22534) | [30:22649](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22649) |

### Provider management


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Provider settings | [30:22682](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22682) | [30:22805](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22805) | [30:22768](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22768) | [30:22891](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22891) |
| Connection result | [30:22928](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-22928) | [30:23039](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23039) | [30:23008](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23008) | [30:23119](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23119) |
| Remove provider | [30:23150](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23150) | [30:23255](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23255) | [30:23228](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23228) | [30:23333](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23333) |
| Routing | [30:23802](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23802) | [30:23923](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23923) | [30:23887](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-23887) | [30:24008](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24008) |
| Reordered routes | [30:24044](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24044) | [30:24155](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24155) | [30:24125](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24125) | [30:24236](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24236) |
| Model sampling | [30:24266](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24266) | [30:24375](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24375) | [30:24345](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24345) | [30:24454](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24454) |
| Rate limits | [30:24484](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24484) | [30:24599](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24599) | [30:24566](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24566) | [30:24681](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24681) |
| Model capabilities | [30:24714](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24714) | [30:24823](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24823) | [30:24793](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24793) | [30:24902](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24902) |

### Connections and tools


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Integrations | [30:24932](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-24932) | [30:25065](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25065) | [30:25024](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25024) | [30:25157](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25157) |
| Discord setup | [30:25198](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25198) | [30:25309](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25309) | [30:25278](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25278) | [30:25389](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25389) |
| Tools and access | [30:25420](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25420) | [30:25551](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25551) | [30:25510](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25510) | [30:25641](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25641) |
| MCP servers | [30:25682](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25682) | [30:25799](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25799) | [30:25766](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25766) | [30:25883](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25883) |
| MCP configuration | [30:25916](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-25916) | [30:26039](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26039) | [30:26003](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26003) | [30:26126](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26126) |
| Discovered tools | [30:26162](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26162) | [30:26273](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26273) | [30:26242](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26242) | [30:26353](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26353) |
| Tool grant | [30:26384](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26384) | [30:26501](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26501) | [30:26467](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26467) | [30:26584](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-26584) |
| Revoke connection | [30:27026](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27026) | [30:27133](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27133) | [30:27104](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27104) | [30:27211](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27211) |
| Skills | [30:27240](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27240) | [30:27355](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27355) | [30:27323](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27323) | [30:27438](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27438) |
| Import skill | [30:27470](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27470) | [30:27579](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27579) | [30:27550](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27550) | [30:27659](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27659) |
| Skill details | [30:27688](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27688) | [30:27815](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27815) | [30:27777](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27777) | [30:27904](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27904) |
| Skill instructions | [30:27942](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-27942) | [30:28049](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28049) | [30:28020](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28020) | [30:28127](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28127) |
| Skill versions | [30:28156](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28156) | [30:28259](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28259) | [30:28232](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28232) | [30:28335](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28335) |
| HTTP tools | [30:28362](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28362) | [30:28471](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28471) | [30:28442](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28442) | [30:28551](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28551) |
| HTTP configuration | [30:28580](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28580) | [30:28703](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28703) | [30:28666](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28666) | [30:28789](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28789) |
| Sandbox | [30:28826](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28826) | [30:28947](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28947) | [30:28911](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-28911) | [30:29032](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29032) |
| Isolation result | [30:29068](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29068) | [30:29177](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29177) | [30:29147](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29147) | [30:29256](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29256) |
| Executable profile | [30:29286](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29286) | [30:29397](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29397) | [30:29367](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29367) | [30:29478](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29478) |
| Capability access | [30:29508](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29508) | [30:29633](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29633) | [30:29596](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29596) | [30:29721](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29721) |
| Input schema | [30:29758](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29758) | [30:29863](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29863) | [30:29835](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29835) | [30:29940](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-29940) |

### Team and system


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Team | [30:30410](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30410) | [30:30545](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30545) | [30:30503](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30503) | [30:30638](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30638) |
| Member details | [30:30680](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30680) | [30:30799](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30799) | [30:30764](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30764) | [30:30883](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30883) |
| Change role | [30:30918](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30918) | [30:31019](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31019) | [30:30994](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-30994) | [30:31095](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31095) |
| Suspend account | [30:31120](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31120) | [30:31217](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31217) | [30:31194](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31194) | [30:31291](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31291) |
| Invitations | [30:31314](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31314) | [30:31427](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31427) | [30:31396](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31396) | [30:31509](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31509) |
| Invite teammate | [30:31540](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31540) | [30:31641](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31641) | [30:31616](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31616) | [30:31717](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31717) |
| Invitation created | [30:31742](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31742) | [30:31847](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31847) | [30:31820](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31820) | [30:31925](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31925) |
| Team policies | [30:31952](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-31952) | [30:32063](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32063) | [30:32032](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32032) | [30:32143](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32143) |
| Bearer member | [30:32174](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32174) | [30:32273](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32273) | [30:32248](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32248) | [30:32347](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32347) |
| Email configuration | [30:32372](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32372) | [30:32493](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32493) | [30:32457](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32457) | [30:32578](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32578) |
| System | [30:32614](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32614) | [30:32749](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32749) | [30:32707](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32707) | [30:32842](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-32842) |
| Diagnostics | [30:33258](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33258) | [30:33381](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33381) | [30:33344](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33344) | [30:33467](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33467) |
| Request activity | [30:33504](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33504) | [30:33627](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33627) | [30:33590](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33590) | [30:33713](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33713) |
| Logs | [30:33750](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33750) | [30:33871](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33871) | [30:33835](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33835) | [30:33956](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33956) |
| Execution history | [30:33992](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-33992) | [30:34113](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34113) | [30:34077](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34077) | [30:34198](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34198) |
| Restore defaults | [30:34234](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34234) | [30:34329](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34329) | [30:34306](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34306) | [30:34401](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34401) |

### Exceptional cases


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Confirm deletion | [30:34424](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34424) | [30:34544](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34544) | [30:34515](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34515) | [30:34635](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34635) |
| Ownership request | [30:34664](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34664) | [30:34782](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34782) | [30:34753](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34753) | [30:34871](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34871) |
| Empty history | [30:34900](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34900) | [30:34979](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34979) | [30:34953](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-34953) | [30:35032](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35032) |
| Empty files | [30:35058](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35058) | [30:35138](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35138) | [30:35113](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35113) | [30:35193](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35193) |
| Loading files | [30:35218](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35218) | [30:35294](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35294) | [30:35270](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35270) | [30:35346](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35346) |
| Access denied | [30:35370](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35370) | [30:35457](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35457) | [30:35438](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35438) | [30:35525](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-35525) |
| Drawer active / Automations | — | — | [31:11627](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=31-11627) | [31:11738](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=31-11738) |

### Review launchers


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Review | [31:11846](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=31-11846) | [31:12089](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=31-12089) | [31:11968](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=31-11968) | [31:12211](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=31-12211) |

### Revised access states


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Other options | [38:11412](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11412) | [38:12026](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12026) | [38:11719](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11719) | [38:12333](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12333) |
| Invitation code | [38:11414](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11414) | [38:12028](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12028) | [38:11721](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11721) | [38:12335](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12335) |
| Verification sent | [38:11416](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11416) | [38:12030](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12030) | [38:11723](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11723) | [38:12337](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12337) |
| Sign in closed | [38:11418](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11418) | [38:12032](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12032) | [38:11725](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-11725) | [38:12339](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12339) |

### Simulated email


| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Auth email / Reset | [38:12640](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12640) | [38:12690](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12690) | [38:12665](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12665) | [38:12715](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12715) |
| Auth email / Verification | [38:12652](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12652) | [38:12702](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12702) | [38:12677](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12677) | [38:12727](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=38-12727) |

## Appendix B · Component master index

Sizes are Figma reference boxes. Use the corresponding parent layout for production sizing. Component names are design references, not a requirement to add 54 separate React files.


| Component or variant | Frame ID | Sample size (px) | Radius (px) |
|---|---|---|---|
| Atlas/Button / Primary | [29:3654](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3654) | 300 × 46 | 10 |
| Atlas/Button / Secondary | [29:3656](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3656) | 300 × 46 | 10 |
| Atlas/Button / Destructive | [29:3658](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3658) | 300 × 46 | 10 |
| Atlas/Button / Disabled | [29:3660](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3660) | 300 × 46 | 10 |
| Atlas/Field / Input | [29:3664](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3664) | 300 × 46 | 10 |
| Atlas/Field / Select | [29:3666](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3666) | 300 × 46 | 10 |
| Atlas/Field / Error | [29:3668](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3668) | 300 × 46 | 10 |
| Atlas/Status / Ready | [29:3672](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3672) | 300 × 46 | 10 |
| Atlas/Status / Pending | [29:3674](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3674) | 300 × 46 | 10 |
| Atlas/Status / Failed | [29:3676](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3676) | 300 × 46 | 10 |
| Atlas/Row / Default | [29:3680](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3680) | 300 × 46 | 10 |
| Atlas/Row / Selected | [29:3682](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3682) | 300 × 46 | 10 |
| Atlas/Row / Menu | [29:3684](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3684) | 300 × 46 | 10 |
| Atlas/Feedback / Loading | [29:3688](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3688) | 300 × 46 | 10 |
| Atlas/Feedback / Empty | [29:3690](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3690) | 300 × 46 | 10 |
| Atlas/Feedback / Error | [29:3692](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3692) | 300 × 46 | 10 |
| Atlas/Feedback / Notice | [29:3694](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3694) | 300 × 46 | 10 |
| Atlas/Content / Message | [29:3698](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3698) | 300 × 46 | 10 |
| Atlas/Content / Approval | [29:3700](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3700) | 300 × 46 | 10 |
| Atlas/Content / Artifact | [29:3702](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3702) | 300 × 46 | 10 |
| Atlas/Content / Preview | [29:3704](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=29-3704) | 300 × 46 | 10 |
| Pattern/Dialog | [33:11467](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11467) | 470 × 162 | 16 |
| Pattern/Approval | [33:11475](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11475) | 470 × 162 | 16 |
| Pattern/Artifact | [33:11483](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11483) | 470 × 162 | 16 |
| Pattern/Job progress | [33:11491](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11491) | 470 × 162 | 16 |
| Pattern/Notification | [33:11499](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11499) | 470 × 162 | 16 |
| Pattern/Empty state | [33:11507](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11507) | 470 × 162 | 16 |
| Pattern/File preview | [33:11515](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11515) | 470 × 162 | 16 |
| Pattern/Message | [33:11523](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11523) | 470 × 162 | 16 |
| Pattern/Recovery | [33:11531](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11531) | 470 × 162 | 16 |
| Icon button/square-pen | [33:11540](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11540) | 46 × 46 | 10 |
| Icon button/search | [33:11544](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11544) | 46 × 46 | 10 |
| Icon button/folder | [33:11548](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11548) | 46 × 46 | 10 |
| Icon button/files | [33:11551](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11551) | 46 × 46 | 10 |
| Icon button/clock | [33:11556](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11556) | 46 × 46 | 10 |
| Icon button/shield | [33:11560](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11560) | 46 × 46 | 10 |
| Icon button/settings | [33:11563](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11563) | 46 × 46 | 10 |
| Icon button/ellipsis | [33:11567](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11567) | 46 × 46 | 10 |
| Icon button/chevron-right | [33:11572](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11572) | 46 × 46 | 10 |
| Icon button/message-square | [33:11575](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11575) | 46 × 46 | 10 |
| Icon button/x | [33:11578](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11578) | 46 × 46 | 10 |
| Icon button/user-round | [33:11582](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11582) | 46 × 46 | 10 |
| Icon button/Atlas | [33:11586](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11586) | 46 × 46 | 10 |
| List/Table header | [33:11590](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11590) | 1500 × 62 | 0 |
| List/Table row | [33:11595](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11595) | 1500 × 62 | 0 |
| List/Menu row | [33:11600](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11600) | 1500 × 62 | 0 |
| List/Selected row | [33:11605](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11605) | 1500 × 62 | 0 |
| List/Loading row | [33:11610](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=33-11610) | 1500 × 62 | 0 |
| Auth / Password phone / Masked | [37:11414](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=37-11414) | 342 × 46 | 9 |
| Auth / Password phone / Visible | [37:11420](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=37-11420) | 342 × 46 | 9 |
| Auth / Password desktop / Masked | [37:11431](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=37-11431) | 360 × 46 | 9 |
| Auth / Password desktop / Visible | [37:11437](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=37-11437) | 360 × 46 | 9 |
| Auth / Remember me / Unchecked | [37:11448](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=37-11448) | 150 × 46 | 9 |
| Auth / Remember me / Checked | [37:11451](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=37-11451) | 150 × 46 | 9 |