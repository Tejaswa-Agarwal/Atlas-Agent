# Hybrid parity checklist

Branch `atlas-hybrid-ui` starts at `76d510a`. Only the three handoff files changed since reviewed application `80f55ab`. [Frame links by size and mode](Atlas-Hybrid-Spec.md#appendix-a--direct-figma-frame-index) and [node lookup](Atlas-Hybrid-Index.json) cover 628 frames and 54 component variants. All 682 URLs occur in the spec. This checks the handoff only.

## Stage 0 · offline references available

The offline package at fbd062a supersedes online access. Extract it outside the repo. Its prompt and specification match the adjacent documents byte for byte. Stage 1 WIP covers default tokens, local font, drawer, rail and opt-in last turn metadata. Visual checks pending.

## Coverage map

Each row applies to all IDs in its named Appendix A groups, including corresponding Main screens and Exceptional cases. Check all available theme and size combinations. Record specific node exceptions, role, reference and capture paths when each slice is tested. The comparison tool pairs initial surfaces. Detailed control geometry remains under review.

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

Stage 2 WIP uses compact sign-in and secondary bearer and invitation screens. The real email-first enrollment and factor challenge remain server-driven. Compared initial 390 and 1440 light access captures and 390 drawer to the package. Empty history and account controls still differ. Full matrix pending.

Stage 3 WIP adds in-memory drafts, direct assistant selection, task starters and pending actions access. No persisted files or draft text in browser storage. Pending actions currently link to the existing scoped review queue. Indicator counts and explicit preview behavior need review.

Stage 4 WIP adds scoped project and location panels, folder shortcuts, file columns and scheduling shortcuts. Tests now follow the secondary pending actions path. Timestamp and file size remain visible inline on phones.

Stage 5 WIP introduces local personal navigation, linked profile and security actions and selectable theme samples. Settings links use existing account routes. Fixed drawer focus targeting a hidden rail item. Retest with keyboard and both roles.

Stage 6 WIP adds an operator-only overview backed by existing team and controller endpoints, live routing order, activity bars and an assistant index. Admin and owner guards remain on each route. No live calls to providers or changes to cognition.

Stage 7 WIP checks first found a hidden focus target, old login and approval selectors and ambiguous project selectors. Switched focus to Close, scoped workflow assertions to their intended regions and fixed the invitation dialog type. Preview reader uses explicit safe existing text or image endpoints. Desktop pane is modal and cannot reproduce native page rendering.

### Offline comparison

Run `python scripts/check_hybrid_recovery.py --screenshots /tmp/hybrid-recovery
python scripts/check_hybrid_upload.py --screenshots /tmp/hybrid-upload
python scripts/review_hybrid.py /tmp/refhy /tmp/h10surf /tmp/review.html` after capturing the Hybrid surface suite into /tmp/h10surf. Open the resulting standalone page locally. It pairs 32 screens in both sizes and themes by manifest ID and checks PNG dimensions. Only use disposable accounts. The closest matching workflow can differ in state, particularly the empty file library, invite, password recovery and assistant directory. This is a review tool, not an automatic visual pass.

Tablet WIP restores the 64 px rail between 768 and 1199 px with overlay navigation. Files and Providers now use the shorter handoff titles. The provider list retains explicit per-provider configuration because saved credentials, model selection and enablement are independent.

A repeat 390 px pass exposed a stale provider editor when reopening immediately after save. Invalidate the provider list synchronously on save/removal so Configure is available again only with fresh server data.

Navigation check `python scripts/check_hybrid_navigation.py` passed with 51 disposable conversations at 320, 360, 390, 768, 1024, 1199, 1200 and 1440 px plus 844 × 390 landscape. It exercises the rail breakpoint, first 50 entries, visible Next on taller screens, footer, Escape, Back, restored focus and retained draft. Physical keyboard and touch devices remain unqualified.

Settings mobile WIP follows 16:1663. Profile opens the full account area including Sign out. Appearance, palette and grouped links replace the repeated heading and section picker on this landing view. Assistant and memory expands to existing destinations.

The offline viewer supports side-by-side and adjustable overlay. Chromium 156 verified switching pairs, image decoding and 50% overlay. With the disposable FastAPI fixture, Linux /proc reported 71,768 KiB controller RSS at readiness and a 75,088 KiB high-water mark after the navigation run. Playwright counted 18 browser requests from sign-in through nine sizes, excluding fixture creation. This excludes Chromium memory, actual inference and document workers.

The first phone comparison found desktop assistant links below the grouped destinations due to selector specificity. Hide those duplicates, expose account access in the preferences header and align the empty chat heading closer to 30:7780's phone counterpart.

### 2026-12-14 qualification record

Run in a disposable environment with existing optional test extras, Playwright and Chromium. Use `npm ci --prefix frontend` for a clean install. Keep the ZIP outside runtime assets. The locked frontend production build passed with the existing chunk size warning.

| Command | Observed scope |
|---|---|
| `python -m pytest -q` | 319 passed, 10 live opt-ins skipped, two deprecation warnings (Starlette test client and discord audioop). No live provider qualification. |
| `python -m pytest -q tests/test_conversations.py` | 4 passed after adding scoped activity assertions. |
| `python scripts/check_surface_browser.py --hybrid --screenshots /tmp/h10surf` | 32 landing states × light/dark × 1440/390 passed overflow, button naming and base contrast checks. Smallest tested base contrast 6.26. Repeated access, chat and appearance after the final CSS adjustment. |
| `python scripts/check_stitch_browser.py --screenshots /tmp/h9flow` | Passed at 360, 390, 430, 768, 1024, 1440 and 1920 plus owner setup. Provider fixture exercised immediate model reselection following the stale editor fix. This run spanned the phone preferences update. |
| `python scripts/check_workspace_browser.py` | Member denied administration, administrator overview available, keyboard navigation, transcript and integration checks passed at 1280 and 390. |
| `python scripts/check_account_browser.py` and `python scripts/check_stitch_approvals.py` | Account lifecycle, transfer, approval, rejection and cross-account denial passed at 1280 and 390. |
| `python scripts/check_chat_browser.py` | Chat, generation, pause/resume, reconnect, approvals and history at 1280 and 390. |

[Tracked examples](../../docs/dashboard/hybrid/README.md) are disposable captures. Full local review HTML pairs 128 images and checks dimensions. Some are closest workflow matches. No full 628-state geometry sign-off. Outstanding checks include populated file and project operations, all nested editors, pending/revoked decisions, role-specific drawer variants, slow and interrupted flows, translated labels, physical keyboards and touch, 200% zoom, screen readers, Firefox and WebKit. The ZIP references take precedence over historical Phase 2 decisions.

Files WIP moves upload and folder creation into the heading, makes bulk selection optional, groups folder changes under Folder actions and separates text notes. Workspace scope stays explicit for personal and shared storage.

Projects WIP expands the selected project to the full work area. Reads shared conversations in recent order, reuses the scoped project list for Files and the managed page for Access. Membership counts remain unavailable on the list without additional queries.

Phone comparison WIP places workspace selection in the Files header, moves search to the top bar, puts folders first, and keeps the Unfiled filter available beside sorting.

The 320 px visual check caught a wrapping Select button even though the outer page passed overflow checks. The toolbar now uses one grid. Test individual control bounds as well as search in both screens.

A reload during slide rendering timed out once. A separate controlled fixture reproduced a missed publication when the list loaded before the active-job lookup. Read the queue snapshot first, then load files even if the lookup fails. Retry only the lookup without submitting another job. This ordering addresses the reproduced race. The original timeout has no trace proving its cause.

Active chat WIP applies the assistant mark and compact copy control. Approval cards show the target and scope, direct denial and a review step before Approve once. This deliberately keeps a positive decision behind the exact change or operation preview. Stale decisions refresh the list without replaying the call.

### Populated project and library checks

Run `python scripts/check_hybrid_library.py --screenshots /tmp/h18`. Passed in Chromium at 320, 390, 768 and 1440 px in both themes. Scope changes, filter clearing, long names, explicit selection and toolbar geometry exercised. Independent viewer session verified 404 before membership, download after admission, no mutation controls, and both listing and direct download blocked after revocation. Controlled publication at the queue boundary failed before the recovery change and passed afterward, including a simulated 503 on task lookup. The real disposable slide cancel, retry, reload and image decode flow subsequently passed on desktop and phone. See refreshed [project and library images](../../docs/dashboard/hybrid/README.md).

### Active conversation evidence

After building, run these with Playwright, Chromium and the optional document dependencies installed. Use only disposable fixtures.

```sh
python scripts/check_surface_browser.py --hybrid --screenshots /tmp/hybrid-landing
python scripts/check_hybrid_library.py --screenshots /tmp/hybrid-library
ATLAS_CHAT_SCREENSHOTS=/tmp/hybrid-chat python scripts/check_chat_browser.py
python scripts/check_hybrid_history.py --screenshots /tmp/hybrid-history
python scripts/check_hybrid_editors.py --screenshots /tmp/hybrid-notes
python scripts/check_hybrid_recovery.py --screenshots /tmp/hybrid-recovery
python scripts/check_hybrid_upload.py --screenshots /tmp/hybrid-upload
DRAWER_IMAGES=/tmp/hybrid-drawer python scripts/check_hybrid_drawer.py
DENIED_IMAGES=/tmp/hybrid-denied python scripts/check_hybrid_denied.py
PICKER_IMAGES=/tmp/hybrid-pickers python scripts/check_hybrid_pickers.py
python scripts/check_hybrid_library_chat.py
python scripts/review_hybrid.py /tmp/refhy /tmp/hybrid-landing /tmp/review.html --library /tmp/hybrid-library --chat /tmp/hybrid-chat --history /tmp/hybrid-history --memory /tmp/hybrid-notes --upload /tmp/hybrid-upload --recovery /tmp/hybrid-recovery --drawer /tmp/hybrid-drawer --denied /tmp/hybrid-denied --pickers /tmp/hybrid-pickers --editors --coverage designs/hybrid/COVERAGE.md
```

The chat capture uses the Ember palette and System preference. Emulated OS changes switch the palette and appearance together. A previous palette-only attempt left light surfaces in dark captures and was discarded. Compare artifacts and pending requests to Chat, expanded review to Prototype / Review write. The examples use a protected personal text change, not the shared PDF in the export. The user sees an additional review step before an affirmative decision. Original and proposed contents remain visible during confirmation. Approval expiry is enforced by the backend. Offline devices, real external tool calls and the full editor state matrix remain unqualified.

The final active chat capture passed both 1440 and 390 px in Chromium, including the protected write after reload, continued generation, PDF download, document task cancellation, retry, image preview and SSE reconnection. The offline viewer passed an image decoding and overlay check with 140 pairs, using previously captured landing screens plus populated library and active chat overrides. This verifies the review workflow, not every frame's visual alignment.

History WIP adds scoped Chat history and Archive views under the existing chat route. Search stays in the drawer on smaller viewports. Archived conversations open read-only with existing creator controls. The drawer archive shortcut scrolls with history, preserving footer space.

Private archive rows now use existing conversation detail and settings calls for restore. Shared project rows keep restoration in creator-only conversation settings.

History and archive add 12 captures through --history /tmp/h22. The local review now validates 152 pairs. Private restore uses existing confirmation and project archives keep their normal permission checks. Rail return from history passed with a retained draft.

Memory, Automations and Team now use the approved concise titles, contextual actions and stacked phone filters. Retained scope and account-status selectors for permission clarity. Both theme pairs and the save flows passed in Chromium.

The service index uses role-filtered links and the existing owner email editor. System groups current overview readings and loads runtime records when expanded. Phone category headers return to chat. No synthetic telemetry or reset operation. Owner and administrator service visibility passed on desktop and phone.

WIP editor pass adds phone dialogs for invitations, note changes and job creation. Invitation expiry matches the 86400-second API. Preserve required names, memory kind and numeric intervals. Schedule data has no independent timezone or assistant field. Verify both themes with check_surface_browser.py --hybrid and review_hybrid.py --editors.

The initial centered editor pass differed from the desktop PNGs. Rechecking inline editing with the parent list hidden, focus restored on close and destructive confirmation still modal.

Native size checks found desktop list headings at y=52 or 70, editor headings at 91 and phone editor headings at 122. Align to y=107 and 90 respectively, with explicit ±4 px regression checks. Validate close in the phone header and Escape in schedules.

Both native viewport sizes passed the seven heading checks in both themes. Memory deletion now keeps the underlying form mounted during confirmation. WIP cancellation and unsaved draft regression in check_hybrid_editors.py.

## Verification through 67748c4

[Screen inventory](COVERAGE.md) tracks 212 image comparisons covering 208 of 628 screen IDs. The viewer switched pairs and decoded images with 50% overlay. This inventory includes earlier populated library, conversation and drawer fixtures. The 54 standalone components still need independent treatment. Compare native screenshots in [the review](../../docs/dashboard/hybrid/README.md). The inventory records comparison availability only.

- The full pytest run passed 319, skipped 10 opt-in live cases and reported two dependency deprecations. No backend change. The isolated browser fixture initially omitted migrations and failed before controller startup. Recreating it with tracked migrations fixed startup.
- Surface checks passed 37 screens in both themes at 1440 × 920 and 390 × 844. Memory, Team, Automations, System, Integrations, Invite teammate and Create schedule met the 4 px title anchor check. Color measurements for muted text were 6.26 and 9.08. These checks do not cover all controls.
- Memory save and reload, forced colors with 390 px available height, long content, keyboard focus, preserved drafts on both Escape and Cancel, and confirmed deletion passed in both themes. Navigation, history, libraries and approvals passed. The approval runner logged cancellation during scheduler shutdown after both successful viewport results. No database lock observed.
- Navigation recorded 18 browser requests, 72,136 KiB controller RSS at readiness and 75,428 KiB high-water RSS. Entry chunk 588.14 kB and 182.82 kB gzip. Chromium, inference and office conversion memory excluded. This is a disposable measurement.
- Remaining gaps include non-Chromium engines, physical touch keyboard behavior, true browser zoom at 200%, unpaired interaction states, control geometry and assistive technology. No production deployment or live provider verification.

Verified upload recovery keeps unfinished File objects in the current library dialog. A confirmed prior upload leaves the retry list. Ambiguous failures require explicit acknowledgement and never automatically replay. Closing aborts the local transfer.

WIP interrupted response checks cover controlled throttling on an explicit route, cancellation, partial text, preservation of newer drafts and no automatic replay. The Auto route successfully fell back during the initial throttling experiment. The first Horde assertion used the old notice selector. Rechecking the status in its new location.

Recovery passed at 390 and 1440 in Chromium including both theme captures. The existing run API omits completed and interrupted prompts after reload. Restore draft is limited to the current account’s latest matching local submission. It does not replay tools, change models or submit the restored draft. A cancelled stream exposes actual partial text in execution details. The reference's progress percentage is unavailable and is omitted.

Upload selection shows the scoped destination, supports adding and removing individual files, and renders measured XHR progress while retaining cancellation. Tests pause a real batch request before rejection.

Library listing recovery adds indeterminate progress, scoped empty state and explicit retry. Test each viewport and theme with an independent member and hold the listing and upload responses separately.

Library controls passed member loading, listing retry, empty state, file removal, upload progress, retry and lost-response checks at both native sizes and themes. The initial retry check raced the last upload because the title switched during transfer. Now it waits for dialog dismissal. The server reports no list progress percentage. The listing shows an indeterminate indicator and retains location and note controls. The 34-surface suite, chat and library checks passed. The seven-width workflow passed after updating the Horde error locator.

Manual invitation entry WIP uses a separate masked field before acceptance. Direct links still open the account form. Bearer login keeps Remember me since the session endpoint honors it. Access captures precede all credential entry.

Mobile light review of Other options, Invitation code and Token access confirmed the stacked actions and masked fields. Fixtures leave secrets blank. Remember me remains available on bearer sign-in for existing session duration control, shifting the action below its reference position. Account browser checked invitation links at 1280 and manual entry at 390.

### Mobile selection · 2bbbcbb
Run `DRAWER_IMAGES=/tmp/drawer python scripts/check_hybrid_drawer.py` and pass `--drawer /tmp/drawer` to the review script. The 390 × 844 Chromium fixture passed 24 route checks across owner and member, both themes. Providers highlights Administration. Members have no Administration entry. Escape restores focus. The 51-chat check passed all nine sizes (controller high water 75,180 KiB, disposable Linux fixture). Build passed with the existing chunk warning. Overlay checked 228 pairs, 224 distinct screens. Fixture dates, archive access, focus rings and the page behind the scrim differ from the export.

Account menu ca7f83f · The ellipsis opens the nested Account view and focuses Account settings. The name retains direct navigation. Chromium checked both roles in both themes, plus account lifecycle at 1280 and 390. Member history uses real empty threads grouped under No messages. Offline overlay passed for 230 pairs (226 unique).

### Denied deep links · a76ee59
Run `DENIED_IMAGES=/tmp/denied python scripts/check_hybrid_denied.py` and supply `--denied /tmp/denied` to review_hybrid.py. Chromium checked member links to Providers, return to chat and the distinct missing page at 390 and 1440 in light and dark. No provider-setup or admin/overview requests during denied navigation. The reference shows an administrator sidebar and assumes permissions changed. Atlas retains the member shell and avoids claiming a role change. Chat and workspace regression scripts passed at 1280 and 390 before the final spacing and breadcrumb adjustment. The isolated production build passed all four denial checks after that adjustment. Overlay passed for 234 comparisons, 230 unique screens.

### Chat pickers · f1563d7
Run `PICKER_IMAGES=/tmp/pickers python scripts/check_hybrid_pickers.py` and include `--pickers /tmp/pickers` in review_hybrid.py. Select a model, return to automatic, save a custom free model and choose a granted skill with draft retention passed at 390 and 1440 in both themes. Build and overlay passed (246 pairs, 242 distinct). Scoped catalog data, provider warnings and worker details take precedence over sample labels. The compact native route shortcut remains. The original smoke locator targeted the old modal close button. Narrow screens use the shell close button and wide screens the Chat breadcrumb. Selection uses the existing route API and local per-message override. These checks exercise fixture providers, not live generation.

Tool preferences and Attachments · 1befe97 passed picker checks at both sizes and themes. Protected approvals and background selection remain visible. Overlay passed 254 comparisons (250 unique). The smoke assertion expected older size guidance. Retest with updated copy. Saved library browsing still outstanding.

### Library attachment selection · 111b0b4
The picker opens the current scope on demand, supports search and 50-row paging and stages a single file without sending it. Updated four attachment captures. Personal staging passed in check_hybrid_pickers.py. In check_hybrid_library_chat.py a separate member saw project files without personal files, then received 404 after losing membership between listing and download at 390 and 1440. The test uses bearer auth for fixture creation and the normal browser cookie for download. The 390 upload smoke needed the shell Close selector for two former dialogs. The picker intentionally closes immediately on selection. Save to chat and Send retain their existing behavior.

### Conversation editors · 0181a92

The private chat fixture exercises cancel from Delete conversation with an unsent draft. The editor links to the assistant directory without rebinding existing history. Archive stays a checkbox until Save changes. Private message clearing retains a second confirmation. Project chats do not offer private clearing. Selection and cancellation passed at both reference sizes and themes. The viewer decoded 262 pairs covering 258 distinct screens. The 390 light comparison showed the expected title, scope, review message, cancel row and separate destructive action. Fixture titles, the real assistant name and checkbox differ from sample data. The earlier seven-width run passed after updating the two legacy attachment close locators.

Verification of 0181a92 passed the production build, 390 and 1280 chat workflow, seven-width smoke and setup, interrupted runs, history, project revocation, picker and nine-size navigation. Fixture controller peak 75,632 KiB. Vite entry 598.65 kB (185.70 gzip) retains the chunk warning.
