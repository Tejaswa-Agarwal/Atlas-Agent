# Atlas web console

## Hybrid branch

Use [the bundled handoff](designs/hybrid/Atlas-Hybrid-Spec.md) and the offline ZIP as the design authority. The local Instrument Sans font and semantic light/dark tokens live in frontend/src/hybrid.css and the entry module. The 64 px rail keeps its 244 px companion panel from 1200 px upwards. At 768–1199 px use the secondary overlay. Phones use a drawer capped at 310 px. Compare both themes at 1440 × 920 and 390 × 844 before signing off.

## Phase 2 content

Use frontend/src/surfaces.css for the shared reading width, headings, labeled fields and compact management rows. Put frequent actions next to the relevant item, secondary changes in disclosures and sensitive actions in explicit review flows. Keep mobile forms in one column. See [paired examples](docs/dashboard/phase-2/README.md) and [contrast checks](UI_REVIEW.md).

## Earlier shell notes

The active console uses ClawUI’s shell, navigation, tokens, login and grouped chat formats. The Atlas adapter keeps Geist for interface text and JetBrains Mono for code. The 258px desktop sidebar collapses to a 78px icon rail and becomes a modal drawer at 1100px or below. Theme modes are System, Light and Dark, with Ember, Slate and Paper palettes. Atlas views use the shell’s semantic surface, border, typography and accent tokens. The existing React views retain their role gates and domain-specific layouts. [Source and licence mapping](THIRD_PARTY_NOTICES.md)

## Historical Stitch reference

## Reference status

The approved ZIP is extracted under `designs/stitch_atlas_ai_agent_platform/`. It contains 35 screenshot and HTML pairs and the Atlas Precision AI and Obsidian Precision design documents. Atlas Precision AI determines the typography and layout, with the chosen remake screenshot resolving screen-specific color or spacing differences.

| Surface | Target under `/dashboard/` | Reference folders |
| --- | --- | --- |
| Sign-in, owner setup, invitation | `#access` | `login_initial_owner_setup_remake` |
| New, active, and execution chat | `#chat` | `chat_new_thread_remake`, `chat_active_conversation_remake`, `chat_execution_workspace`, `mobile_chat_remake`, `chat_pristine_light_theme` |
| Shell | Shared | `mobile_navigation_drawer` and chat remake shells |
| Projects | `#projects` | `projects_management_remake` |
| Files | `#files` | `workspace_files_artifacts_remake` |
| Agent settings | `#agents` | `agent_configuration_remake` |
| Providers | `#providers` | `settings_providers_remake`, `mobile_settings_preferences_remake`, `settings_pristine_light_theme` |
| Memory | `#memory` | `memory_entity_graph`, `mobile_memory_knowledge_remake` |
| Tools and approvals | `#tools` | `tools_skills_approvals` |
| Automations | `#automations` | `automations_scheduled_tasks`, `mobile_automations_connectors_remake` |
| Integrations | `#integrations` | `integrations_hub`, `mobile_automations_connectors_remake` |
| Team | `#team` | `team_management_rbac_remake` |
| Infrastructure | `#infrastructure` | `infrastructure_settings` |
| Account | `#account` | `personal_account_settings_remake` |

Targets record planned navigation and do not indicate implementation. Use Geist at 13px for dense controls, 15px/24px for long-form text, and 36px/44px for desktop display titles. Use JetBrains Mono at 11–12px for technical labels and code. Use a 240px desktop rail and a 56px compact tablet rail, with a drawer and bottom navigation on mobile. Use hairline separators, 4px control radii, 8px panel radii, and indigo for primary actions.

## Shared frontend requirements

Build with React, TypeScript, Vite, locally compiled Tailwind CSS, Lucide, Geist, and JetBrains Mono. Derive design tokens from the reference files. Include light, dark, and system preference modes. Serve the compiled frontend through FastAPI under `/dashboard/`. The following design mapping is retained for historical reference.

## Screen and API audit

The screen names below come from the redesign brief. The table above maps the approved references to target routes. Endpoints are relative to `/v1` unless shown otherwise.

| Screen | Current API support and limits |
| --- | --- |
| Authentication and owner setup | `/browser/state`, `/browser/login`, `/browser/claim`, `/browser/accept`, `/browser/logout`, and `/browser/invitations`. The session uses an HTTP-only cookie and browser mutations require origin and CSRF checks. |
| New chat and conversations | `/conversations` supports search, listing, creation, settings, and deletion. `/session` supplies transcript history. `/conversations/{cid}/routes` and `/conversations/{cid}/files` support named-thread model preference and attachments. |
| Execution and approvals | `/runs` supports submission, status, cancellation, and authorized SSE replay. `/job-events` gives owner-scoped background updates. `/write-proposals` supports pending proposals, detail, and approval or rejection. |
| Projects and team | `/projects`, `/projects/{pid}/members/{uid}`, `/users`, `/users/{uid}/role`, and administrator lists. Team audit requires owner access. Project selection controls the scope of shared conversations, memory, and files. |
| Providers and models | `/provider-setup` supports configuring the bundled free routes, saved connection tests, and model discovery. `/admin/routing` persists routing policy. Custom providers remain unavailable. |
| Agent personality and skills | GET and PUT /agent-settings resolve and save tone and system directives. The remake’s tone cards and directive editor sit beside the effective settings on desktop and stack on mobile. Skill management, emblems and autonomy controls remain unavailable. |
| Memory and knowledge | `/memories` supports scoped search, edit, deletion, import, and export. A separate knowledge index and ingestion flow remain unavailable. |
| Workspace files and artifacts | `/workspace` supports authorized personal and project text files. Run results and conversation attachments have distinct scopes and APIs. |
| Automations | `/jobs` and `/job-schedules` support job creation, owner-scoped status, cancellation, schedule creation and stopping. The interval-based contract defines the available scheduling controls. |
| Integrations and connectors | Current overview health includes Discord. There is no browser endpoint for managing connector credentials or enabling new integrations. |
| Infrastructure | `/health`, `/admin/overview`, `/admin/requests`, and `/admin/jobs` provide health and operational projections. Dedicated resource telemetry remains unavailable. |
| Personal account settings | `/me` provides the current identity and `/browser/logout` ends the browser session. Theme can be stored locally. Account edits and password changes remain unavailable. |

Use stable signed-in scopes throughout the client. Keep same-origin cookie and CSRF handling, SSE replay and cancellation, and server-side authorization. Where a design shows unavailable features, explain the limitation in the relevant control.

## Verification checklist

Capture desktop and mobile screenshots of each implemented screen and compare them with the reference inventory. Verify layouts at 360, 390, 430, 768, 1024, 1440, and 1920 CSS pixels. Check keyboard routes, navigation and dialog focus, scroll behavior, and actual API effects with a disposable database and mock inference provider. Track verified screens and reference deviations in this file as they are implemented.


## Staged implementation review

The mapped routes are implemented in the React preview. The supplied desktop and mobile images remain the visual baseline. The shell adopts the remake colors, 240px desktop rail, 56px tablet rail, mobile navigation, and centered empty composer. Execution details use observed run events and work as a side panel on desktop and an overlay on smaller screens.

The prototypes contain example identities, providers, tokens, and telemetry. The UI shows actual signed-in identity, configured routes, and reported status. Prototype actions that need missing APIs stay unavailable. Project details omit prototype metrics that Atlas cannot report. Files use a scoped text list and preview in place of the example directory tree. Owner setup uses a one-time code and operator login, matching the existing API. Light colors follow the light references while keeping the shared component geometry.

The built client now opens at `/dashboard/`; the original preview paths remain aliases. The previous console remains accessible at `/dashboard/legacy/`. Visual differences described here remain under review. The new UI has no independent gateway, Node.js runtime, or database.

The staged browser suite captured 15 states at each of the seven requested widths. It exercised named conversation creation and rename, streaming and cancellation, provider route selection, history search, project creation, file writes, memory creation, schedule creation, invitations, appearance and logout. The mock transport is used for inference and no hosted-provider check was performed. The browser suite also verified the fresh owner claim with a disposable controller and invitation redemption in a separate browser session. Owner setup has separate 390px and 1440px captures.


The project detail panel includes an administrator-only membership action. It uses existing project and membership permissions. Infrastructure adds a compact request and job table populated only by the server's administrative projections. Resource telemetry and prototype metrics remain unavailable.


Account now follows the remake's identity row and two-pane grouping. Personal access tokens and hardware keys use explicit unavailable states. The approval screen follows the original authorization queue and review hierarchy. Atlas shows the actual original and proposed file content in two columns where space allows and stacks them on phones. The review captures use proposals generated through the real file tool and a mock inference provider.


The composer attachment picker lets operators upload, download, and reuse files for the current named conversation. Free OpenRouter model selection uses the existing route preference API. The inspector lists user-scoped job events while its activity section is expanded.

Conversation history uses a collapsible side panel beside the transcript at 768px and wider. Phones use a focus-contained dialog to leave room for scope selection and search. Named threads support direct hash links. Code fences share the same renderer during generation and after reload.

Infrastructure uses a four-metric activity summary with expandable daily counts from the administrative overview. Host telemetry remains unavailable.

Agents includes a Tool restrictions panel under the scoped settings. Each checkbox indicates a restriction at the selected scope. The text below the tool identifies all effective blockers for the current operator, including role, configuration and inherited policy. Read-only viewers can inspect those states.

Agents displays the scoped execution controls with effective chat and job ceilings and their sources. The limit editor uses the existing settings scope and read-only authorization states.

The provider configuration dialog shows catalog-reported image input, tool calling and streaming beside the selected model. Missing metadata appears as Unknown. Chat attachment controls state the image-route requirement.

Model Providers includes a rate-limit panel with a refresh control, reported model, and separate provider and controller wait values.

Model Providers shows a separate OpenRouter quota card with daily limit, used and remaining counts. It uses an explicit check/refresh action and distinguishes missing quota metadata from a zero count.

Approved custom routes appear in Model Providers with the fixed endpoint and model. The shared Configure dialog adds a credential-removal confirmation for a saved custom route.

An approved local Ollama route appears in Model Providers. Its shared Configure dialog shows the fixed model and endpoint, discovery and connection-test actions, and no credential field.

The Gemini route appears in Model Providers after deployment opt-in. Its Configure dialog shows the pinned model, free-tier key requirement, discovery, connection test and credential removal.

The Groq route appears in Model Providers after deployment opt-in. The dashboard shares the pinned hosted provider controls with Gemini.

The chat composer shows a status message when the selected model is known to reject images. The existing attachment and draft controls allow recovery after choosing another route.

The Integrations route shows the observed Discord connection state to administrators, with a consistent Configure modal and confirmation for restoring deployment settings.
