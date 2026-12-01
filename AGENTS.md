# Working on Atlas

Atlas is a self-hosted team agent. The web application is the primary interface for members and operators. A fresh installation must lead an owner through setup, provider configuration and invitations, then let an invited member chat from a browser. Discord and Telegram are optional clients. Routine operation must be possible without SSH or editing configuration files.

Read [ARCHITECTURE.md](ARCHITECTURE.md) for the requirements, [PROJECT_STATUS.md](PROJECT_STATUS.md) for the implemented baseline and [ROADMAP.md](ROADMAP.md) for milestone acceptance. The [README](README.md) is the runbook for the current release. Read [HANDOFF.md](HANDOFF.md) when starting a new session.

## Delivery rules

- Inspect the relevant FastAPI routes, application services, SQLite migrations and existing clients before changing behavior. Preserve the versioned API, current installation data, free-only routing policy, file approvals and authenticated worker protocol.
- Deliver each configurable capability as a working vertical slice. Include persistence, validation, server-side authorization, the browser control, its real runtime effect, failure feedback and tests. A settings form is complete when an authorized user can change a setting, reload, and observe the effective behavior. Omit controls for unimplemented operations.
- Reuse application services across web, API and messaging clients. Resolve identity, project membership, tool permissions, limits and approval policy on the server. Recheck access before releasing private results or applying changes after an approval wait.
- Keep prompts, attachments, tokens and provider secrets out of administrative projections and ordinary logs. Treat model output, imported memory, Markdown, filenames and tool results as untrusted data. Never put secrets in a frontend build or return stored provider keys.
- Prefer React, TypeScript, Vite and Tailwind CSS for the expanded client. Build static assets before deployment and serve them through FastAPI. Preserve existing console routes during migration. Target one controller process, SQLite WAL and about 1 GB RAM. Put browser automation and expensive work on isolated workers.
- Develop milestone by milestone. Test API permission denials, cancellation, retries and restart behavior where relevant. Exercise the normal browser flow on desktop and mobile, including keyboard navigation and errors. Use temporary databases for destructive, restore and membership tests.
- Update the status document with what was verified, deployment prerequisites and remaining gaps. Keep setup instructions synchronized with the release that actually ships. Use opt-in live provider tests only with the configured free routes.


## Development and Git hygiene

- Work from the existing private GitHub repository. Use Python 3.12+, install `requirements-dev.txt`, and run the offline suite before enabling any live checks. Use a disposable database and fake provider transport for routine verification.
- Keep real `.env` files, provider keys, bearer tokens, setup and invitation codes, installation keys, databases, local workspace data and chat transcripts out of Git. The tracked `.env.example` is a blank credential template. Inspect staged changes before committing.
- Use only free inference with the supplied NVIDIA and OpenRouter keys. Run live checks only with explicit opt-in and valid free-route credentials. Keep the approved hosted endpoints pinned and bind future custom routes to their own credentials and policy.
- Preserve the existing browser path `/dashboard/` and versioned client contracts. Review migrations against existing installs and verify that unauthorized users cannot enumerate or retrieve another scope's data.
