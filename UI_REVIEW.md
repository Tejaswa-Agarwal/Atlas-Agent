# Control UI review

## Hybrid review · in progress

[194 native screenshots with reference IDs and observations](docs/dashboard/hybrid/README.md) · [Reproduction and open checks](designs/hybrid/PARITY.md)

The earlier Phase 2 layouts below are historical. The offline package replaces live design access. Matching dimensions and passing navigation tests do not establish visual parity.

[Phase 2 visual review with 42 desktop and phone comparisons](docs/dashboard/phase-2/README.md) · [Qualification](PROJECT_STATUS.md)

## Earlier shell review

Compared official openclaw/openclaw 419b3d6274373d38f1ff3d03949f890d464c3d46 (ui/src/app-navigation.ts, styles/sidebar-rail.css, styles/app-sidebar.css, styles/chat, styles/config.css, styles/command-palette.css, pages/chat and e2e/mobile-sidebar-sections.e2e.test.ts) against Atlas. Ran the published 2026.12.10 Control UI in Chromium at 1360×850 and 390×810 with local gateway responses. The reference has a 52px rail, adjacent session panel, quiet title row and a bottom composer even with no messages. Mobile keeps one title and a drawer. No upstream runtime or assets needed.

## Disposition by surface

1. Replace the stacked history, three always competing navigation groups and full-width search bar. Keep Chat, Projects, Files and Memory as rail links. Assistant opens Directory, Assistant Settings, Automations and Approvals. Keep provider routing, integrations, team and infrastructure in a separate operator panel with owner-only agent management and identity documents. Cognition stays reachable via explicit owner search and its URL only. Keep the installed version at the foot.
2. Unify active and new chat headers. Keep attachment, model, tools and send/stop in one composer, skill selection conditional, inspector and conversation settings contextual. Keep file cards, approvals, progress and error recovery inline. Keep search, archive, scope and new chat in history. No decorative health, setup or microphone buttons.
3. Give account and integrations local section navigation, separate from the global rail. Retain all seven personal sections and the role-filtered connections, MCP, skills, HTTP, sandbox and access editors. Keep scoped library, memory and project actions with their records. Preserve validation, loading states, destructive dialogs, login and recovery, approval details and permission gates. Keep deep links and command search. No proposed permanent feature removals.
4. Check keyboard focus, compact drawers, collapsed access, theme contrast, overflow and role filtering in disposable browser workflows. Compare screenshots before qualification.

## Browser comparison

[Desktop chat](docs/dashboard/desktop.png) · [Mobile chat](docs/dashboard/mobile.png) · [Settings](docs/dashboard/settings.png) · [Mobile team administration](docs/dashboard/team.png)

Compared the published UI running on loopback against these light-theme Atlas captures on disposable data. At 1360 × 850 the reference and Atlas both reserve approximately 310 px for rail plus session panel. Both align the 768 px conversation column with a bottom composer. The 390 px layouts collapse both navigation columns into a drawer. Atlas keeps project filtering, archive and search visible in history and uses a native model selector with a searchable catalog. Its composer is taller to accommodate touch targets and optional tool controls. The reference fixture had no model configured, so its setup notice was excluded from layout matching. Atlas uses local permissions and provider state.

The previous Atlas header duplicated page names and kept account controls alongside a second conversation toolbar. The React title now occupies the existing shell header. Desktop management pages use their own headings. The compact drawer holds account and search when an active conversation needs its toolbar. Atlas keeps theme preferences, amber accents, static assets and its own terminal mark. No new upstream code, images, packages or gateway connection were added. Existing third-party notices still apply.

## Route and control audit

| Surface | Placement and retained actions |
| --- | --- |
| Access, invite, registration, password recovery, verification, MFA | Standalone access flows, outside the signed-in rail. Keep existing field validation and challenge steps. |
| Chat | Rail, contextual recent list, search, project scope and archives. New chat uses the plus icon. Conversation settings owns rename, archive, clear and delete where permitted. |
| Transcript and composer | Hover or keyboard focus reveals desktop edit and regenerate, touch layouts expose both. Retain copy, citations, file preview, revisions, downloads, background controls and approvals. Execution details and inspector remain opt-in. |
| Projects, files, memory | Direct links. Keep project membership controls scoped to projects. Keep file and memory selection, import, edits and destructive confirmations in context. |
| Directory, assistant settings | Assistant panel. Keep agent selection separate from configuration. Scope, behavior, tools and limits remain in the existing editor. |
| Automations and approvals | Assistant panel. Retain schedules, run history and manual queue review alongside inline review. |
| Settings | Gear. Personal sections replace history on wide screens. Compact layouts use local navigation and phones use one picker. |
| Manage agents and documents | Owner entries in Administration. Preserve publishing, grants, identity documents and advanced controls inside editors. |
| Cognition | Existing owner URL or explicit search. No rail or default palette entry. |
| Model providers | Administration. Summary rows retain name, model, enablement and configuration. Endpoint is in the editor. Preserve quota, rate limits, routing and model discovery. |
| Integrations | Administration. Connections and authorized extension editors share one route. Section links become one picker on phones. |
| Team | Administration. Keep invitations primary. Team options holds bearer members and owner mail and registration settings. User-specific actions stay on the selected account. |
| Infrastructure | Administration. Preserve existing health, logs, audit and operational panels. No repeated global connectivity badge. |

No changes to route authorization, persistence or capability availability. The review covers surface groups and action families. Individual third-party configuration combinations and every possible permission state were not exhaustively exercised.

## Phase 2 checkpoints

Compared 62 fresh baseline views on 8866cde and the previous seven-width run with OpenClaw e6aea45 source under ui/src/pages and published 2026.12.10 running with a disposable gateway fixture. Projects, sessions, channels, skills and logs showed the list hierarchy. Some nested settings views remained at skeletons and the automation inventory rejected the fixture. Used their SettingsSection, SettingsDisclosure and SettingsStatus source as design guidance only.

The comparison pairs cover 31 fresh surfaces and 11 workflow states. Chat retains the searchable modal, history drawer and opt-in inspector. Those already separated occasional actions, so changes there focus on entry points, spacing and reading flow. Assistant and provider forms use disclosures. Project files carry the selected scope. Extensions share connection rows and expose setup when relevant. Personal forms use one section at a time. Review the before and after images at full size before approving release.

The running reference used Chromium with fixture responses. Source review included ui/src/pages/{projects,sessions,skills,channels,logs,cron,profile,agents,model-providers,approvals,config}. No new upstream code or assets were imported. Atlas keeps its own inline approvals, role filters, personal settings and file workflows. The reference does not have an equivalent for every Atlas screen. No permanent feature removals proposed.

## Phase 2 accessibility checks

Run `python scripts/check_surface_browser.py --screenshots /tmp/atlas-surfaces` after building. The smoke test checks viewport overflow, unnamed buttons and four computed token pairs. Light and dark ratios respectively were 11.84 and 13.09 for body text, 16.52 and 16.82 for headings, 5.45 and 7.61 for muted text and 6.64 and 8.32 for text on the accent. Keyboard selection and navigation were tested separately. This does not certify every state, alternate palette, touch keyboard or screen reader.
