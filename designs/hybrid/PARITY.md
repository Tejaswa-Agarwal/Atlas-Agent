# Hybrid parity checklist

Branch `atlas-hybrid-ui` starts at `76d510a`. Only the three handoff files changed since reviewed application `80f55ab`. [Frame links by size and mode](Atlas-Hybrid-Spec.md#appendix-a--direct-figma-frame-index) and [node lookup](Atlas-Hybrid-Index.json) cover 628 frames and 54 component variants. All 682 URLs occur in the spec. This checks the handoff only.

## Stage 0 · access pending

The Cloud proxy rejected CONNECT to both www.figma.com and api.figma.com with HTTP 403. The Figma plugin installation returned incomplete. No read of the [source page](https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-668) has succeeded. Retrieve its current rendered frames, child layers and variable bindings before editing any surface. Start with 29:3602, 33:11465, 37:11412, 33:11394 and 2:668. The drawer requires 19:2887, 19:2665, 25:3396 and 25:3697. The older drawer demonstrations, review launchers and mock email overlays must never ship.

## Coverage map

Each row applies to all IDs in its named Appendix A groups, including corresponding Main screens and Exceptional cases. Check all available theme and size combinations. Record specific node exceptions, role, reference and capture paths when each slice is tested. Every candidate comparison remains pending.

| Stage and reference groups | Existing routes and components in frontend/src | Server operations and roles | Required browser evidence |
|---|---|---|---|
| 1 · Drawer views, highlights, Menu and History hidden | shell.tsx, navigation.ts, chat-history.tsx | Session and scoped conversation lists for all roles, operator links only for admin and owner | 50 chats, pinned footer, history collapse, focus and Back |
| 2 · Access and Revised access states | access.tsx, api.ts | Browser login, factor, register-request, enrollment, reset, invitation and unclaimed setup | Open and closed registration, invalid links, reveal, keyboard and recovery |
| 3 · Chat, Conversation and remaining Prototype states | chat.tsx, chat-history.tsx, agent-directory, tools via operations.tsx | Authorized conversation, route, upload, run, pending write and exact-call decisions | Stream, cancel, resume, explicit document preview, deny, expiry and revocation |
| 4 · Projects, Files, Project and file workflows, Automation | management.tsx and operations.tsx | Project membership, library selection, transforms, schedules and jobs subject to grants | Scope change, denied writes, progress, cancellation and reload |
| 5 · Settings and Personal settings | account.tsx, agents.tsx, operations.tsx for memory | Own profile, devices, export, deletion, scoped knowledge and ownership protections | Isolation, confirmations, security and transfer |
| 6 · Administration, Assistants, Providers, Provider management, Connections and tools, Team and system | managed-agents.tsx, agent-documents.tsx, management.tsx, operations.tsx and integration editors | Operators manage permitted services, team and diagnostics. Owner gates on agents, identity, MCP, skills, HTTP, sandbox and inventory | Denied deep links, revocation, route order, redaction and unavailable workers |
| 7 · All applicable IDs | All preceding routes | Real server enforcement on disposable fixtures | Section 8 matrix, accessibility, geometry, layout, requests, memory and bundle measurements |

## Baseline

Run `npm run build --prefix frontend` then `python scripts/check_surface_browser.py --hybrid --screenshots /tmp/atlas-hybrid-baseline` on this checkpoint. Use disposable Chromium only. The 31 existing access and owner surfaces at 1440 × 920 and 390 × 844 in both modes are starting views. Nested operations, other roles, long histories and Figma comparisons need separate coverage. Keep raw fixture images outside the production bundle.
