# Codex prompt · Atlas Hybrid frontend

Use this prompt only after the owner authorizes implementation. Attach Atlas-Hybrid-Spec.md and, if available, Atlas-Hybrid-Index.json. Copy the instructions below into Codex.

---

Implement the approved Atlas Hybrid frontend in Tejaswa-Agarwal/Atlas-Agent on atlas-clawui. Scope this task to UI parity and existing behavior. Do not start Milestone 5, deploy, push, merge, publish, change production data, remove backend functionality or rewrite the platform. Preserve unrelated changes. Respect repository instructions and the user's authorization.

**Figma is the visual source of truth.** Open https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=6-668 using read-only Figma access. Read Atlas-Hybrid-Spec.md completely, including the decision hierarchy and frame index. Atlas-Hybrid-Index.json provides direct links by screen, width and theme. Do not modify Figma. Do not infer appearance from the current app, a prior PDF, old prompts, early directions or OpenClaw screenshots. Do not design a fourth direction. This is a full main-screen implementation. A sidebar reskin is insufficient.

## Start with evidence

1. Inspect repository instructions, git status, branch and current HEAD. Compare to the reviewed baseline 80f55ab9ff49a6476858c0bc57a171b710d1aaa3. If the checkout differs, reconcile changes before editing. Do not force checkout, discard work or assume old API behavior.
2. Verify Figma access using the connection that can read this file. For each implementation slice retrieve its exact frames, screenshot, child hierarchy, variants, spacing, dimensions, typography and tokens for 1440 × 920 and 390 × 844 in light and dark. Read child nodes when a parent response is truncated. Use targeted requests and cache the references. Capture baseline screenshots with disposable data. Never upload production content or secrets.
3. Make a parity checklist mapping frame IDs to components, routes, roles, API operations, responsive behavior, tests and deviations. Keep this current throughout the task. If an asset or screen is inaccessible, do not guess. Identify the precise node, error and missing decision, proceed with independent verified work, and request the missing reference where needed.
4. Preserve actual server contracts over illustrative prototype behavior. Never hard-code fixture accounts, password values, route results, quotas, job timings or authorizations. Preserve the session client, CSRF, permission checks, project scope and approval-bound execution. If a service gap blocks an action, record it for review instead of inventing an endpoint or showing fake success.

## Required references

- Main page 6:668. Foundations 29:3602, patterns 33:11465, authentication controls 37:11412, handoff 33:11394, IA 2:668.
- Review launchers 31:11846, 31:11968, 31:12089 and 31:12211 are navigation aids only. Never ship them.
- Desktop dark chat 16:4023, phone dark chat 16:4225. Inspect both light equivalents and all document, history, progress and approval states in the index.
- Approved mobile drawer https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=19-2887 and light 19:2665. Member variants 25:3396 and 25:3697. Use the actual overlay nodes over the older comparison board. Drawer / New chat and Drawer / Automations were superseded by the full workflow screens.
- Compact authentication https://www.figma.com/design/EZVAbWvjWmleBER8VP4Psm?node-id=30-3709 and 30:3602, 30:3638, 30:3673. Closed-registration variants 38:11418, 38:11725, 38:12032 and 38:12339. Follow all linked access screens including Other options. Do not use legacy full-width method rows.

## Implementation requirements

Work in coherent, verified slices. Use existing React/Vite, FastAPI and SQLite boundaries. Keep the one-controller, approximately 1 GB host viable. Use shared semantic tokens, local Instrument Sans and existing icon primitives. Reuse business logic and API clients. Favor small components, scoped CSS, flexible layouts and lazy imports. Do not embed screenshots, paste exported absolute-position canvases into production or add a heavy dashboard framework.

1. Build foundations and the responsive shell. Separate desktop history from the 64 px rail. On mobile use the 310 px dismissible drawer at 390 px, not an oversized menu. New chat, Search chats, Projects, Files and Automations stay direct. Only date-grouped history scrolls. Pin Administration for authorized users, Settings and account. Preserve focus, safe areas, drafts, viewport and scroll. Remove duplicate mobile history affordances. Providers is inside Administration.
2. Implement compact authentication. Center the form, password eye, small unchecked Remember me alongside Forgot password, Sign in immediately below and optional Create account text. Other sign-in options contains bearer and manual invitation. Support direct invitation links. Respect the real email-first registration, enrollment, verification, owner claim, reset, 2FA and recovery contracts. Never simulate an email notification in production.
3. Implement the full chat lifecycle. Consistent assistant/model selectors, direct attachments and tool preferences, bottom composer above the keyboard, automatic authorized matching, optional manual skill, streaming, stop, retry, background progress, message actions and artifacts. Document previews open only when requested. Preserve inline approval details, permission checks, exact-call restrictions, pending indicator and revocation. Remove the standalone Approvals navigation item. Preserve its functionality and old deep links.
4. Build Projects, Files and Automations using each actual main frame and its nested flows. Respect selection, file scope, project membership, supported transformations, schedule versus job semantics and durable execution. Never auto-retry shared writes.
5. Implement personal settings, assistant preferences, scoped memory, profile, data export, linked accounts, session security and ownership protections. Keep frequently used controls visible and reserve overflow for rare actions.
6. Implement authorized Administration, agent lifecycle and identity, providers and fallback routing, integration editors, tools, skills, sandbox, team, mail and diagnostics. Distinguish owner, admin, member and viewer. Enforce existing server permissions on every action and deep link. Keep cognition hidden from everyday navigation.
7. Run the full test and screenshot matrix in section 8. Include denied roles, account isolation, disabled registration, approval expiry, slow and failed operations, mobile keyboard, long history, loading, no-data and recovery states. Use actual test commands found in the repo, including npm run build --prefix frontend. Compare the rendered layouts against Figma at identical sizes, both themes. Do not declare parity because builds pass. Fix deviations, rerun checks, and explain any unresolved differences with node IDs and screenshots.

Deliver the changes for review only. Provide a concise change summary, coverage matrix with links to reference and actual screenshots, test results, performance measurements, unresolved API gaps, accessibility findings and deviations. Clearly separate what was tested from what was inferred. Stop before release or unrelated milestones.