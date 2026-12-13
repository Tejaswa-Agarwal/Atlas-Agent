# Atlas screen review · Phase 2

[Design reference and test notes](../../../UI_REVIEW.md)

Open a frame at full resolution to inspect it. The first pair in each panel uses desktop Chromium and the second uses a 390px viewport. The 1360px light views and matching dark phone views use clean disposable controllers before and after the change. The 1440px workflow views use the preceding dashboard qualification and its rerun. Fixture content, identifiers and timestamps can vary. These are first viewports. Controls below the fold, intermediate states and live integrations need separate workflow checks.

## New chat

Draft starters leave the text editable. Secondary choices share one composer menu. Automatic tool intent uses English cues and attachments.

| Before | After |
| --- | --- |
| ![New chat before at 1360px](before/chat-1360-1360.png) | ![New chat after at 1360px](after/chat-1360-1360.png) |
| ![New chat before at 390px](before/chat-1360-390.png) | ![New chat after at 390px](after/chat-1360-390.png) |

## Conversation

Keep reading width stable and group message actions with their turn. Long code still scrolls within the block.

| Before | After |
| --- | --- |
| ![Conversation before at 1440px](before/chat-active-1440-1440.png) | ![Conversation after at 1440px](after/chat-active-1440-1440.png) |
| ![Conversation before at 390px](before/chat-active-1440-390.png) | ![Conversation after at 390px](after/chat-active-1440-390.png) |

## History

Collapse history independently and keep search with the list. Phones use the drawer.

| Before | After |
| --- | --- |
| ![History before at 1440px](before/conversation-history-1440-1440.png) | ![History after at 1440px](after/conversation-history-1440-1440.png) |
| ![History before at 390px](before/conversation-history-1440-390.png) | ![History after at 390px](after/conversation-history-1440-390.png) |

## Model selection

Keep search and route selection near the prompt. Inventory comes from fixture providers.

| Before | After |
| --- | --- |
| ![Model selection before at 1440px](before/chat-model-catalog-1440-1440.png) | ![Model selection after at 1440px](after/chat-model-catalog-1440-1440.png) |
| ![Model selection before at 390px](before/chat-model-catalog-1440-390.png) | ![Model selection after at 390px](after/chat-model-catalog-1440-390.png) |

## Chat artifacts

Keep file previews and download actions with the reply. Preview depends on file type.

| Before | After |
| --- | --- |
| ![Chat artifacts before at 1440px](before/generated-document-1440-1440.png) | ![Chat artifacts after at 1440px](after/generated-document-1440-1440.png) |
| ![Chat artifacts before at 390px](before/generated-document-1440-390.png) | ![Chat artifacts after at 390px](after/generated-document-1440-390.png) |

## Execution history

Keep run diagnostics behind the conversation detail action. Provider timings are synthetic.

| Before | After |
| --- | --- |
| ![Execution history before at 1440px](before/execution-1440-1440.png) | ![Execution history after at 1440px](after/execution-1440-1440.png) |
| ![Execution history before at 390px](before/execution-1440-390.png) | ![Execution history after at 390px](after/execution-1440-390.png) |

## Projects

Keep creation prominent and omit empty detail panels. Project activity is limited to existing API data.

| Before | After |
| --- | --- |
| ![Projects before at 1360px](before/projects-1360-1360.png) | ![Projects after at 1360px](after/projects-1360-1360.png) |
| ![Projects before at 390px](before/projects-1360-390.png) | ![Projects after at 390px](after/projects-1360-390.png) |

## Selected project

Open files using the selected project scope. Requires project access.

| Before | After |
| --- | --- |
| ![Selected project before at 1440px](before/projects-1440-1440.png) | ![Selected project after at 1440px](after/projects-1440-1440.png) |
| ![Selected project before at 390px](before/projects-1440-390.png) | ![Selected project after at 390px](after/projects-1440-390.png) |

## Library

Group location, search and sort ahead of contextual file actions. Empty personal library.

| Before | After |
| --- | --- |
| ![Library before at 1360px](before/files-1360-1360.png) | ![Library after at 1360px](after/files-1360-1360.png) |
| ![Library before at 390px](before/files-1360-390.png) | ![Library after at 390px](after/files-1360-390.png) |

## File operations

Keep selection controls local to the workbench. Large selections may require scrolling.

| Before | After |
| --- | --- |
| ![File operations before at 1440px](before/files-1440-1440.png) | ![File operations after at 1440px](after/files-1440-1440.png) |
| ![File operations before at 390px](before/files-1440-390.png) | ![File operations after at 390px](after/files-1440-390.png) |

## Memory

Move under Assistant and group transfer actions in a menu. Existing memory scopes still apply.

| Before | After |
| --- | --- |
| ![Memory before at 1360px](before/memory-1360-1360.png) | ![Memory after at 1360px](after/memory-1360-1360.png) |
| ![Memory before at 390px](before/memory-1360-390.png) | ![Memory after at 390px](after/memory-1360-390.png) |

## Directory

Start a conversation from an assistant row and expand capabilities on demand. One default assistant in fixture.

| Before | After |
| --- | --- |
| ![Directory before at 1360px](before/agent-directory-1360-1360.png) | ![Directory after at 1360px](after/agent-directory-1360-1360.png) |
| ![Directory before at 390px](before/agent-directory-1360-390.png) | ![Directory after at 390px](after/agent-directory-1360-390.png) |

## Assistant preferences

Put everyday behavior ahead of advanced instructions. Effective settings are expandable.

| Before | After |
| --- | --- |
| ![Assistant preferences before at 1360px](before/agents-1360-1360.png) | ![Assistant preferences after at 1360px](after/agents-1360-1360.png) |
| ![Assistant preferences before at 390px](before/agents-1360-390.png) | ![Assistant preferences after at 390px](after/agents-1360-390.png) |

## Tool preferences

Separate everyday behavior from permissions and limits. Effective permissions remain server controlled.

| Before | After |
| --- | --- |
| ![Tool preferences before at 1440px](before/assistant-tools-1440-1440.png) | ![Tool preferences after at 1440px](after/assistant-tools-1440-1440.png) |
| ![Tool preferences before at 390px](before/assistant-tools-1440-390.png) | ![Tool preferences after at 390px](after/assistant-tools-1440-390.png) |

## Agent management

Keep lifecycle and defaults in a disclosure. Owner access required.

| Before | After |
| --- | --- |
| ![Agent management before at 1360px](before/manage-agents-1360-1360.png) | ![Agent management after at 1360px](after/manage-agents-1360-1360.png) |
| ![Agent management before at 390px](before/manage-agents-1360-390.png) | ![Agent management after at 390px](after/manage-agents-1360-390.png) |

## Managed assistant

Keep pause reachable and advanced changes contextual. No autonomous changes.

| Before | After |
| --- | --- |
| ![Managed assistant before at 1440px](before/manage-agents-1440-1440.png) | ![Managed assistant after at 1440px](after/manage-agents-1440-1440.png) |
| ![Managed assistant before at 390px](before/manage-agents-1440-390.png) | ![Managed assistant after at 390px](after/manage-agents-1440-390.png) |

## Identity documents

Search by filename and open one document at a time. Required documents retain deletion protection.

| Before | After |
| --- | --- |
| ![Identity documents before at 1360px](before/agent-documents-1360-1360.png) | ![Identity documents after at 1360px](after/agent-documents-1360-1360.png) |
| ![Identity documents before at 390px](before/agent-documents-1360-390.png) | ![Identity documents after at 390px](after/agent-documents-1360-390.png) |

## Schedules

Lead with schedule creation and separate job history. Empty queue fixture.

| Before | After |
| --- | --- |
| ![Schedules before at 1360px](before/automations-1360-1360.png) | ![Schedules after at 1360px](after/automations-1360-1360.png) |
| ![Schedules before at 390px](before/automations-1360-390.png) | ![Schedules after at 390px](after/automations-1360-390.png) |

## Approvals

Show one empty state and retain the secondary review queue. Protected requests are also tested inline.

| Before | After |
| --- | --- |
| ![Approvals before at 1360px](before/tools-1360-1360.png) | ![Approvals after at 1360px](after/tools-1360-1360.png) |
| ![Approvals before at 390px](before/tools-1360-390.png) | ![Approvals after at 390px](after/tools-1360-390.png) |

## Model providers

Keep provider rows short and open configuration on demand. Rate observations depend on provider responses.

| Before | After |
| --- | --- |
| ![Model providers before at 1360px](before/providers-1360-1360.png) | ![Model providers after at 1360px](after/providers-1360-1360.png) |
| ![Model providers before at 390px](before/providers-1360-390.png) | ![Model providers after at 390px](after/providers-1360-390.png) |

## Model details

Keep routing and sampling secondary to model choice. No live model qualification.

| Before | After |
| --- | --- |
| ![Model details before at 1440px](before/provider-capabilities-1440-1440.png) | ![Model details after at 1440px](after/provider-capabilities-1440-1440.png) |
| ![Model details before at 390px](before/provider-capabilities-1440-390.png) | ![Model details after at 390px](after/provider-capabilities-1440-390.png) |

## Connections

Pair status and configuration for each connector. External services were not contacted.

| Before | After |
| --- | --- |
| ![Connections before at 1360px](before/integrations-1360-1360.png) | ![Connections after at 1360px](after/integrations-1360-1360.png) |
| ![Connections before at 390px](before/integrations-1360-390.png) | ![Connections after at 390px](after/integrations-1360-390.png) |

## MCP

Keep import available and hide add when no targets exist. No configured target in this capture.

| Before | After |
| --- | --- |
| ![MCP before at 1360px](before/integrations-mcp-1360-1360.png) | ![MCP after at 1360px](after/integrations-mcp-1360-1360.png) |
| ![MCP before at 390px](before/integrations-mcp-1360-390.png) | ![MCP after at 390px](after/integrations-mcp-1360-390.png) |

## Skills

Filter installed skills locally above their rows. No third-party installation during review.

| Before | After |
| --- | --- |
| ![Skills before at 1360px](before/integrations-skills-1360-1360.png) | ![Skills after at 1360px](after/integrations-skills-1360-1360.png) |
| ![Skills before at 390px](before/integrations-skills-1360-390.png) | ![Skills after at 390px](after/integrations-skills-1360-390.png) |

## HTTP tools

Collapse setup instructions for unconfigured targets. No live HTTP tool dispatch.

| Before | After |
| --- | --- |
| ![HTTP tools before at 1360px](before/integrations-http-1360-1360.png) | ![HTTP tools after at 1360px](after/integrations-http-1360-1360.png) |
| ![HTTP tools before at 390px](before/integrations-http-1360-390.png) | ![HTTP tools after at 390px](after/integrations-http-1360-390.png) |

## Sandbox

Show setup when executables are unavailable. No external worker in this fixture.

| Before | After |
| --- | --- |
| ![Sandbox before at 1360px](before/integrations-sandbox-1360-1360.png) | ![Sandbox after at 1360px](after/integrations-sandbox-1360-1360.png) |
| ![Sandbox before at 390px](before/integrations-sandbox-1360-390.png) | ![Sandbox after at 390px](after/integrations-sandbox-1360-390.png) |

## Capability access

Group inventory by source behind expandable sections. Effective access depends on identity and project.

| Before | After |
| --- | --- |
| ![Capability access before at 1360px](before/integrations-capabilities-1360-1360.png) | ![Capability access after at 1360px](after/integrations-capabilities-1360-1360.png) |
| ![Capability access before at 390px](before/integrations-capabilities-1360-390.png) | ![Capability access after at 390px](after/integrations-capabilities-1360-390.png) |

## Team

Keep filtering above member rows and identifiers in details. Single account hides redundant paging.

| Before | After |
| --- | --- |
| ![Team before at 1360px](before/team-1360-1360.png) | ![Team after at 1360px](after/team-1360-1360.png) |
| ![Team before at 390px](before/team-1360-390.png) | ![Team after at 390px](after/team-1360-390.png) |

## Health and logs

Prioritize controller health and recent activity over detailed diagnostics. Fresh fixture has little activity.

| Before | After |
| --- | --- |
| ![Health and logs before at 1360px](before/infrastructure-1360-1360.png) | ![Health and logs after at 1360px](after/infrastructure-1360-1360.png) |
| ![Health and logs before at 390px](before/infrastructure-1360-390.png) | ![Health and logs after at 390px](after/infrastructure-1360-390.png) |

## Profile

Align name and photo forms in a single column. Owner fixture.

| Before | After |
| --- | --- |
| ![Profile before at 1360px](before/account-1360-1360.png) | ![Profile after at 1360px](after/account-1360-1360.png) |
| ![Profile before at 390px](before/account-1360-390.png) | ![Profile after at 390px](after/account-1360-390.png) |

## Account

Separate email management from profile presentation. Email availability varies by installation.

| Before | After |
| --- | --- |
| ![Account before at 1360px](before/account-account-1360-1360.png) | ![Account after at 1360px](after/account-account-1360-1360.png) |
| ![Account before at 390px](before/account-account-1360-390.png) | ![Account after at 390px](after/account-account-1360-390.png) |

## Security

Group password and ownership actions with sensitive options collapsed. Pending transfers remain actionable.

| Before | After |
| --- | --- |
| ![Security before at 1360px](before/account-security-1360-1360.png) | ![Security after at 1360px](after/account-security-1360-1360.png) |
| ![Security before at 390px](before/account-security-1360-390.png) | ![Security after at 390px](after/account-security-1360-390.png) |

## Sessions

Keep sign-out actions beside devices. Browser-reported device identity.

| Before | After |
| --- | --- |
| ![Sessions before at 1360px](before/account-sessions-1360-1360.png) | ![Sessions after at 1360px](after/account-sessions-1360-1360.png) |
| ![Sessions before at 390px](before/account-sessions-1360-390.png) | ![Sessions after at 390px](after/account-sessions-1360-390.png) |

## Preferences

Group appearance and locale controls. Theme follows system by default.

| Before | After |
| --- | --- |
| ![Preferences before at 1360px](before/account-preferences-1360-1360.png) | ![Preferences after at 1360px](after/account-preferences-1360-1360.png) |
| ![Preferences before at 390px](before/account-preferences-1360-390.png) | ![Preferences after at 390px](after/account-preferences-1360-390.png) |

## Privacy and data

Separate data export from destructive actions. Owner deletion restrictions apply.

| Before | After |
| --- | --- |
| ![Privacy and data before at 1360px](before/account-privacy-1360-1360.png) | ![Privacy and data after at 1360px](after/account-privacy-1360-1360.png) |
| ![Privacy and data before at 390px](before/account-privacy-1360-390.png) | ![Privacy and data after at 390px](after/account-privacy-1360-390.png) |

## Connected accounts

Show linking steps beside the integration. No live Discord verification.

| Before | After |
| --- | --- |
| ![Connected accounts before at 1360px](before/account-connected-1360-1360.png) | ![Connected accounts after at 1360px](after/account-connected-1360-1360.png) |
| ![Connected accounts before at 390px](before/account-connected-1360-390.png) | ![Connected accounts after at 390px](after/account-connected-1360-390.png) |

## Sign in

Lead with credentials and defer recovery and invitations to links. Methods depend on installation policy.

| Before | After |
| --- | --- |
| ![Sign in before at 1360px](before/login-1360-1360.png) | ![Sign in after at 1360px](after/login-1360-1360.png) |
| ![Sign in before at 390px](before/login-1360-390.png) | ![Sign in after at 390px](after/login-1360-390.png) |

## Registration

Use a single focused registration form. Public signup requires enablement.

| Before | After |
| --- | --- |
| ![Registration before at 1360px](before/register-1360-1360.png) | ![Registration after at 1360px](after/register-1360-1360.png) |
| ![Registration before at 390px](before/register-1360-390.png) | ![Registration after at 390px](after/register-1360-390.png) |

## Invitation

Keep invitation acceptance separate from regular sign-in. Dummy invitation value.

| Before | After |
| --- | --- |
| ![Invitation before at 1360px](before/invite-1360-1360.png) | ![Invitation after at 1360px](after/invite-1360-1360.png) |
| ![Invitation before at 390px](before/invite-1360-390.png) | ![Invitation after at 390px](after/invite-1360-390.png) |

## Recovery

Show one recovery action and a clear return path. Delivery uses fixtures.

| Before | After |
| --- | --- |
| ![Recovery before at 1360px](before/forgot-1360-1360.png) | ![Recovery after at 1360px](after/forgot-1360-1360.png) |
| ![Recovery before at 390px](before/forgot-1360-390.png) | ![Recovery after at 390px](after/forgot-1360-390.png) |

## Password reset

Keep replacement credentials together in the access form. Dummy reset link.

| Before | After |
| --- | --- |
| ![Password reset before at 1360px](before/reset-1360-1360.png) | ![Password reset after at 1360px](after/reset-1360-1360.png) |
| ![Password reset before at 390px](before/reset-1360-390.png) | ![Password reset after at 390px](after/reset-1360-390.png) |

## Initial setup

Show the claim workflow only on an unclaimed installation. Disposable installation.

| Before | After |
| --- | --- |
| ![Initial setup before at 1440px](before/owner-setup-1440-1440.png) | ![Initial setup after at 1440px](after/owner-setup-1440-1440.png) |
| ![Initial setup before at 390px](before/owner-setup-1440-390.png) | ![Initial setup after at 390px](after/owner-setup-1440-390.png) |
