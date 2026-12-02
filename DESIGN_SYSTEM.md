# Atlas Stitch redesign

## Reference status

The Stitch ZIP is pending. Approved reference folders, screenshots, prototype HTML, and design system documents are required to verify colors, type scales, dimensions, spacing, responsive layouts, and interactions.

Extract the archive into `designs/` and inventory all files before mapping reference folders to routes. Use Atlas Precision AI as the primary reference and Obsidian Precision as the secondary reference. Give each `_remake` reference priority over its corresponding original. Use the original when there is no remake. Map each original and remake to a single product screen.

## Shared frontend requirements

Build with React, TypeScript, Vite, locally compiled Tailwind CSS, Lucide, Geist, and JetBrains Mono. Derive design tokens from the reference files. Include light, dark, and system preference modes. Serve the compiled frontend through FastAPI under `/dashboard/`. Keep the current dashboard available during incremental migration.

## Screen and API audit

The screen names below come from the redesign brief. Reference folder names and client routes are pending inspection of the export. Endpoints are relative to `/v1` unless shown otherwise.

| Screen | Current API support and limits |
| --- | --- |
| Authentication and owner setup | `/browser/state`, `/browser/login`, `/browser/claim`, `/browser/accept`, `/browser/logout`, and `/browser/invitations`. The session uses an HTTP-only cookie and browser mutations require origin and CSRF checks. |
| New chat and conversations | `/conversations` supports search, listing, creation, settings, and deletion. `/session` supplies transcript history. `/conversations/{cid}/routes` and `/conversations/{cid}/files` support named-thread model preference and attachments. |
| Execution and approvals | `/runs` supports submission, status, cancellation, and authorized SSE replay. `/job-events` gives owner-scoped background updates. `/write-proposals` supports pending proposals, detail, and approval or rejection. |
| Projects and team | `/projects`, `/projects/{pid}/members/{uid}`, `/users`, `/users/{uid}/role`, and administrator lists. Team audit requires owner access. Project selection controls the scope of shared conversations, memory, and files. |
| Providers and models | `/provider-setup` supports configuring the bundled free routes, saved connection tests, and model discovery. `/admin/routing` persists routing policy. Custom providers remain unavailable. |
| Agent personality and skills | Chat and run requests can enable available tools. There is no browser API for persistent personality settings or skill management. |
| Memory and knowledge | `/memories` supports scoped search, edit, deletion, import, and export. A separate knowledge index and ingestion flow remain unavailable. |
| Workspace files and artifacts | `/workspace` supports authorized personal and project text files. Run results and conversation attachments have distinct scopes and APIs. |
| Automations | `/jobs` and `/job-schedules` support job creation, owner-scoped status, cancellation, schedule creation and stopping. The interval-based contract defines the available scheduling controls. |
| Integrations and connectors | Current overview health includes Discord. There is no browser endpoint for managing connector credentials or enabling new integrations. |
| Infrastructure | `/health`, `/admin/overview`, `/admin/requests`, and `/admin/jobs` provide health and operational projections. Dedicated resource telemetry remains unavailable. |
| Personal account settings | `/me` provides the current identity and `/browser/logout` ends the browser session. Theme can be stored locally. Account edits and password changes remain unavailable. |

Use stable signed-in scopes throughout the client. Keep same-origin cookie and CSRF handling, SSE replay and cancellation, and server-side authorization. Where a design shows unavailable features, explain the limitation in the relevant control.

## Verification checklist

Capture desktop and mobile screenshots of each implemented screen and compare them with the reference inventory. Verify layouts at 360, 390, 430, 768, 1024, 1440, and 1920 CSS pixels. Check keyboard routes, navigation and dialog focus, scroll behavior, and actual API effects with a disposable database and mock inference provider. Track verified screens and reference deviations in this file as they are implemented.
