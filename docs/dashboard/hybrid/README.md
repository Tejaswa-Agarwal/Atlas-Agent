# Hybrid review · 2026-12-14

Chromium 156, 100% zoom, reduced motion and disposable test data. Login is signed out and the other examples use an owner session. Each link identifies the comparison frame in the offline manifest. Images show Atlas. References remain inside the approved ZIP.

| Screen | Desktop light | Desktop dark | Phone light | Phone dark |
|---|---|---|---|---|
| Conversation history | [30:4628](light-history-1440.png) | [30:4731](dark-history-1440.png) | [30:4693](light-history-390.png) | [30:4796](dark-history-390.png) |
| Archive | [30:4834](light-archive-1440.png) | [30:4915](dark-archive-1440.png) | [30:4887](light-archive-390.png) | [30:4968](dark-archive-390.png) |
| Prototype / Menu | — | — | [19:2665](light-drawer-390.png) | [19:2887](dark-drawer-390.png) |
| Drawer / Search chats | — | — | [25:3397](light-quick-search-390.png) | [25:3698](dark-quick-search-390.png) |
| Sign in closed | [38:11418](light-login-1440.png) | [38:12032](dark-login-1440.png) | [38:11725](light-login-390.png) | [38:12339](dark-login-390.png) |
| New chat | [30:7780](light-chat-1440.png) | [30:7901](dark-chat-1440.png) | [30:7850](light-chat-390.png) | [30:7971](dark-chat-390.png) |
| Settings | [16:1399](light-account-preferences-1440.png) | [16:2861](dark-account-preferences-1440.png) | [16:1663](light-account-preferences-390.png) | [16:3125](dark-account-preferences-390.png) |
| Projects | [6:1157](light-projects-1440.png) | [6:2006](dark-projects-1440.png) | [6:1402](light-projects-390.png) | [6:2251](dark-projects-390.png) |
| Files | [6:670](light-files-1440.png) | [6:1519](dark-files-1440.png) | [6:962](light-files-390.png) | [6:1811](dark-files-390.png) |
| Providers | [16:1787](light-providers-1440.png) | [16:3249](dark-providers-1440.png) | [16:2050](light-providers-390.png) | [16:3512](dark-providers-390.png) |
| Administration | [16:2176](light-administration-1440.png) | [16:3638](dark-administration-1440.png) | [16:2442](light-administration-390.png) | [16:3904](dark-administration-390.png) |
| Automations | [30:12746](light-automations-1440.png) | [30:12851](dark-automations-1440.png) | [30:12812](light-automations-390.png) | [30:12917](dark-automations-390.png) |
| Generated files | [16:2561](light-artifact-1440.png) | [16:4023](dark-artifact-1440.png) | [16:2763](light-artifact-390.png) | [16:4225](dark-artifact-390.png) |
| Pending change | [16:2561](light-approval-1440.png) | [16:4023](dark-approval-1440.png) | [16:2763](light-approval-390.png) | [16:4225](dark-approval-390.png) |
| Expanded change | [19:3059](light-details-1440.png) | [19:3946](dark-details-1440.png) | [19:3508](light-details-390.png) | [19:4395](dark-details-390.png) |

## Findings

Compact login follows the centered reference with empty password fields. The phone chat composer and starters follow the primary layout. The pending link and separate model browser remain visible and differ from the new-chat frame. Phone settings groups assistant links under one disclosure and retains a licence link. Account initials replace the sample avatar. Files and Projects use a shared fixture with long names, scoped folders and a real shared conversation. Scope selection stays visible in the Files heading. Counts and snippets for other projects are omitted because the existing list API provides only IDs and names. Open the selected project to see its authorized conversations. Providers shows all configured rows and real routing data. Quota details depend on provider support. Administration and schedules reflect the available fixture data, including zero activity. Do not infer approval of secondary dialogs or job states from these landing pages.

The conversation examples use fixture-generated PDF and text files plus a separate personal write request. The review card keeps approval behind an explicit preview of the original and proposed text. The reference shows a shared project request. Save, revision and download remain available through the file card. The screenshots were captured with Ember and System in both emulated OS themes.

See [qualification details](../../../designs/hybrid/PARITY.md) for the remaining work.
