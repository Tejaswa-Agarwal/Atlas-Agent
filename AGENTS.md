<!-- Continuity note, 2026-12-31: newest checkpoint. -->
# Start here for the next Atlas coding session

Read [HANDOFF.md](HANDOFF.md) (the dated continuity summary at its top) and [TASKS.md](TASKS.md) before changing code. They distinguish the public default branch, the newer development baseline, verified offline work, and deploy/owner gates. Read the full relevant existing documentation and code too; do not treat a historical note as a present claim.

- This continuity branch preserves the active `atlas-clawui` development baseline. Check the real remote refs and working tree; do not assume the default branch contains the newest work. Do not merge, deploy, or start the approved-design implementation solely because a handoff file exists.
- The repo is currently **public**. The older reference below to a private repository is historical. Keep public documentation limited to project facts and illustrative commands. Never copy private deployment details, credentials, records, logs, real conversations, private Figma material, or account data into the repository.
- Preserve the branch's tested API and authorization model, one-controller SQLite architecture, free-only inference policy, authenticated workers, and phone-first UI. Keep current functionality; build and test narrow vertical slices. Do not add unsupported controls or silently weaken server permissions to match a design.
- In limited coding sessions, select one acceptance-tested task from TASKS, inspect source and existing tests, work until a safe checkpoint, then update HANDOFF, TASKS and affected project docs with commit, actual tests and remaining steps. Use synthetic fixtures; don't spend live provider quota or contact external services without explicit opt-in.
- Never change the deployment, schema state, provider credentials, system service or reverse proxy without explicit authorization for that operation. Do not discard uncommitted work, force-push, or overwrite the only state backup.
- Keep autonomously initiated research, experimental cognition and self-directed background work frozen unless explicitly resumed. User-requested jobs and approved schedules remain within scope.

The existing engineering instructions below are preserved in full, including the previous context-persistence requirements. Apply the newer checkpoint and current branch evidence where historical metadata differs.

---

# Working on Atlas

Atlas is a self-hosted team agent. The web application is the primary interface for members and operators. A fresh installation must lead an owner through setup, provider configuration and invitations, then let an invited member chat from a browser. Discord and Telegram are optional clients. Routine operation must be possible without SSH or editing configuration files.

Read [ARCHITECTURE.md](ARCHITECTURE.md) for the requirements, [PROJECT_STATUS.md](PROJECT_STATUS.md) for the implemented baseline and [ROADMAP.md](ROADMAP.md) for milestone acceptance. The [README](README.md) is the runbook for the current release. Read [HANDOFF.md](HANDOFF.md) when starting a new session.

## Delivery rules

- Inspect the relevant FastAPI routes, application services, SQLite migrations and existing clients before changing behavior. Preserve the versioned API, current installation data, free-only routing policy, file approvals and authenticated worker protocol.
- Deliver each configurable capability as a working vertical slice. Include persistence, validation, server-side authorization, the browser control, its real runtime effect, failure feedback and tests. A settings form is complete when an authorized user can change a setting, reload, and observe the effective behavior. Omit controls for unimplemented operations.
- Reuse application services across web, API and messaging clients. Resolve identity, project membership, tool permissions, limits and approval policy on the server. Recheck access before releasing private results or applying changes after an approval wait.
- Keep prompts, attachments, tokens and provider secrets out of administrative projections and ordinary logs. Treat model output, imported memory, Markdown, filenames and tool results as untrusted data. Never put secrets in a frontend build or return stored provider keys.
- Keep the ClawUI-derived Lit shell and Atlas React views modular. Build TypeScript and Tailwind assets with Vite and serve them through FastAPI. Preserve documented console URLs and third-party licence notices. Target one controller process, SQLite WAL and about 1 GB RAM. Put browser automation and expensive work on isolated workers.
- Develop milestone by milestone. Test API permission denials, cancellation, retries and restart behavior where relevant. Exercise the normal browser flow on desktop and mobile, including keyboard navigation and errors. Use temporary databases for destructive, restore and membership tests.
- Update the status document with what was verified, deployment prerequisites and remaining gaps. Keep setup instructions synchronized with the release that actually ships. Use opt-in live provider tests only with the configured free routes.


## Development and Git hygiene

- Work from the existing private GitHub repository. Use Python 3.12+, install `requirements-dev.txt`, and run the offline suite before enabling any live checks. Use a disposable database and fake provider transport for routine verification.
- Keep real `.env` files, provider keys, bearer tokens, setup and invitation codes, installation keys, databases, local workspace data and chat transcripts out of Git. The tracked `.env.example` is a blank credential template. Inspect staged changes before committing.
- Use only free inference with the supplied NVIDIA and OpenRouter keys. Run live checks only with explicit opt-in and valid free-route credentials. Keep the approved hosted endpoints pinned and bind future custom routes to their own credentials and policy.
- Preserve the existing browser path `/dashboard/` and versioned client contracts. Review migrations against existing installs and verify that unauthorized users cannot enumerate or retrieve another scope's data.
- Keep managed-agent configuration owner-only. Require both user and agent scope for managed context access, and keep autonomous execution separate from private user context. Revalidate tool grants at execution and keep verified observations separate from model assessments. Commit cognitive workspace changes and their approval receipts in the same transaction.

## Permanent development and context persistence

These rules apply to every Atlas development task, coding session, bug fix, feature, and architectural change. The GitHub repository is the authoritative source of project state and development context.

### Start every task

1. Inspect the current Git branch and working tree. Synchronize with the latest remote changes when safe.
2. Read AGENTS.md, PROJECT_STATUS.md, ARCHITECTURE.md, ROADMAP.md, and HANDOFF.md.
3. Review recent commits and relevant source code. Identify unfinished work, known issues, and pending milestones.
4. Continue from the existing implementation. Preserve other contributors' work and all existing uncommitted changes.

### Preserve context before finishing

Update the following files as appropriate and create missing documentation when needed.

- **AGENTS.md** records permanent engineering instructions, conventions, and constraints.
- **PROJECT_STATUS.md** records the current version, implemented features, incomplete work, verification, and known issues.
- **ARCHITECTURE.md** records the current architecture, technical decisions, components, and design changes.
- **ROADMAP.md** records milestone status, remaining priorities, and acceptance criteria.
- **HANDOFF.md** records the development context and the exact next task.
- **CHANGELOG.md** records meaningful changes, fixes, and improvements in chronological order.
- **README.md** records installation, configuration, usage, and deployment.
- **.env.example** documents new or modified environment variables with blank values or non-secret examples.

Keep documentation synchronized with the implementation. Label planned and unverified behavior accurately. Preserve important decisions from conversations in the repository so a future session can resume independently.

Keep HANDOFF.md concise and current. Include the project version and milestone, most recent completed task, implementation state, architectural decisions, relevant files, known bugs and limitations, failed approaches and their causes, latest test results, pending work, the exact recommended next task, and relevant development and deployment commands.

### Validate, commit, push, and verify

Before lengthy testing on every milestone, inspect the diff and check for secrets, then commit and push a clearly labeled incremental WIP checkpoint. Verify its remote SHA. Record validation results and any fixes in follow-up commits. Keep substantial changes recoverable on GitHub. Commit and push after each individual task, even when several tasks belong to the same milestone. Verify the remote branch before starting the next task.

1. Inspect Git status and diffs. Run the relevant tests, linting, and validation, then fix regressions where practical.
2. Update the affected documentation and context files. Review the intended changes for credentials, private data, and unintended files.
3. Stage all intended task-related source, tests, migrations, and documentation. Review the staged diff and make a descriptive commit.
4. Push to the appropriate remote branch. Verify the remote result and record the commit SHA.
5. If the task is incomplete, document the remaining work and preserve safe, meaningful partial progress on an appropriate development branch. Push that branch when permitted. If direct pushing is unavailable, use a pull request or supported Cloud workflow when possible. Report any remaining blocker and the steps needed to recover.

Never force-push, rewrite shared history, bypass branch protection, overwrite another contributor's changes, or discard uncommitted work.

### Protect sensitive information

Maintain an appropriate .gitignore. Never commit or push API keys, tokens, passwords, SSH private keys, real .env files, credential databases, encryption keys, private conversations or memories, sensitive logs, production backups, or unrelated personal files. Preserve engineering knowledge in context documents without copying private data or credentials.

### Report completion

Report the task and features delivered, created or modified files, tests passed, failed or skipped, known limitations, documentation updated, Git branch, commit SHA, push status, and recommended next task. Report deployments, tests, and pushes only when verified.

A task is complete when implementation, relevant validation, documentation, and context persistence are finished and the intended changes are committed and verified on GitHub. Report any unmet requirement as partial or blocked.
