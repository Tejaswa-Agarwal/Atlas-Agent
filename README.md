# Project Atlas

In the Hybrid preview, open **Projects** to choose a shared conversation or its files. In **Files**, check the workspace selector before uploading. Use **Select files** for bulk operations and the folder menu to rename or remove an empty folder. If the task lookup fails, **Retry task lookup** checks for existing work without launching another job. In chat, **Review & approve** opens the proposed operation. **Approve once** confirms it.

On the Hybrid branch, open Chat history to search within the current scope or view archived chats. Restore a private conversation from Archive. Project conversations retain their existing sharing rules. Under Administration, open Integrations for service connections or System for diagnostics and runtime records. Available actions depend on your role.

On the **atlas-hybrid-ui** preview branch, run `npm ci --prefix frontend` and `npm run build --prefix frontend` before starting FastAPI. The static bundle includes local fonts. No design archive, separate frontend server, new environment variable or database migration is required at runtime. For rollback, restore the previous matching application and frontend build. See [Hybrid verification](designs/hybrid/PARITY.md).

**Atlas is an experimental self-hosted, multi-user AI agent platform.** It is not yet a stable production release.

Licensed under [AGPL-3.0-only](LICENSE). Third-party components retain their respective licences; see [Third-party notices](THIRD_PARTY_NOTICES.md). See [Contributing](CONTRIBUTING.md) and [Security policy](SECURITY.md) before submitting changes or reporting vulnerabilities.

Atlas is a lightweight, self-hosted chat controller for Python 3.12+. Phase 1 provides an authenticated FastAPI endpoint, asynchronous NVIDIA NIM and OpenRouter access, automatic fallback, and a SQLite request ledger. Phase 2 adds a bounded tool-calling runtime. Atlas supports per-user credentials, scoped sessions, team roles, an optional Discord slash command and durable scoped memory. Clients can still supply the conversation directly to the stateless chat endpoint. Anyone holding the controller token can consume the configured provider accounts' quotas.

The [web control panel architecture](ARCHITECTURE.md) and [development roadmap](ROADMAP.md) define the browser-first product target. See [project status](PROJECT_STATUS.md) for the current release and [contributor instructions](AGENTS.md) for delivery requirements.

## Run locally

From the repository root on a machine with Python 3.12 and its venv module, start one controller process.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 32
```

Use Node.js 20.19+ or 22.12+ on the build machine. Run `npm ci --prefix frontend` and `npm run build --prefix frontend`, then deploy the complete `app/dashboard/next/` directory with FastAPI. The dashboard returns HTTP 503 with build instructions when assets are missing. Production needs one Python controller. Preserve the existing database, companion installation key and environment when upgrading.

Open [the Atlas dashboard](http://127.0.0.1:8000/dashboard/). A fresh database with no configured owner token opens the owner claim form.

1. The installer reads the one-time code from `data/atlas.sqlite3.claim` and gives it privately to the owner. With a custom database path, append `.claim` to the filename. Enter the code, a username and a password of at least 12 characters.
2. In **Model Providers**, configure NVIDIA NIM or OpenRouter, enter the matching API key, select a free model and save. Use **Test saved connection** to send a real inference request. Configure both to enable fallback.
3. Open **Team** from the sidebar and choose **Invite teammate** and share the private invitation link with its recipient. It expires after 24 hours and can be used once. Remote members need an HTTPS dashboard address reachable from their browsers.
4. The member follows the link, chooses a login and opens **Chat**. Private history belongs to the member. Selecting a project shares that conversation with its authorized participants. Reloading restores saved turns.

**Upgrading from v0.7.** Keep the existing database and environment, including the controller token. SQLite migrates on startup. Choose **Bearer token** at the sign-in screen to use an existing credential. Browser sessions last up to 12 hours. Existing API clients can continue using their bearer headers.

Programmatic clients send a messages array to `POST /v1/chat` with an Authorization bearer header. A successful response includes `request_id`, `provider`, `model`, and `reply`. Supply earlier turns in the same messages array for follow-up questions. The API accepts up to 32 messages of 16,000 characters each and requests up to the configured provider output limit (default 1,024 tokens). The local OpenAPI explorer is available at `/docs`.

## Control console

Sign-in opens **Chat**. Use the icon rail for Chat, Projects and Files. Find **Memory** under **Assistant**. The wrench opens **Assistant**, the monitor opens **Administration** for operators and the gear opens personal **Settings**. On phones open the top-left drawer. Use search or Ctrl/Cmd+K to find a page. The plus beside Recent starts a new chat. Open **Conversation settings** to manage a saved chat and **Execution details** to inspect a response. Model selection and attachments are inside the composer. Open **Chat options** to select a skill, control tool use or run a task in the background. Automatic mode offers authorized tools for attachments, selected skills and common English task phrases. Where this guide says to enable **Tools**, choose **Always offer permitted tools** under **Tool use**. Choose **No tools** to opt out. Protected actions still require approval.

Under **Administration → Team**, use the ellipsis beside **Invite teammate** for **Team options**, including owner email and registration controls. Owners can search for **Cognition** or open `/dashboard/#cognition`. See [dashboard screenshots and navigation](UI_REVIEW.md).

Use **Memory** to manage personal, team, or project notes and exchange Atlas JSON archives of up to 1,000 memories. Imports use the selected scope and current write permissions. Use **Files** for scoped workspace text files with extensions `.txt`, `.md`, `.csv`, and `.json`, up to 16 KiB each.

## Conversations

Use **Run in background** beside the composer to queue an extended request in the current chat. Atlas also queues requests for larger PDF or Word documents when they include a page count, and can move an eligible first tool batch into the queue before running it. The task keeps running with the browser closed. Open **Task limits and progress** to inspect attempts and consumed limits or download saved document sections. You can pause or stop a task, resume a paused task, and retry an eligible provider failure from its last checkpoint. Protected writes can wait for review in the same conversation. The wait keeps the available active time, and it survives a restart until the proposal expires.

For a larger document, ask for one source and the formats you need, such as “Write a 10-page story and attach the PDF and DOCX.” Atlas can save the source in sections and format both outputs from that source. PDF formatting needs the optional reportlab dependency. The browser shows incomplete or failed work with a recovery state. Ordinary interactive runs are interrupted by a controller restart.

Change dark, light, system appearance and the palette in **Account settings → Appearance**.

Start typing in Chat or choose **New chat**. Atlas saves a conversation on the first send and makes a short title from the message. **Search chats** searches titles and messages in the chosen scope. Open the archive beside the search field to find archived chats. **Earlier chats** appears when the current scope has history from connected clients or older versions of Atlas. Existing API and Discord transcripts stay accessible, and selected chat URLs survive reloads.

Project members can read shared conversations, and writable members can contribute. Creators can rename, archive, restore or delete a conversation under **Conversation settings** while they retain scope access. Use **Clear history** to remove messages, run records and conversation attachments from your own private chat while keeping its title. Earlier private history has its own clear action. Separately saved memories, personal workspace files, approval records and jobs have independent lifecycles.

Use **Inference route** in the chat composer to choose an enabled provider and model. A conversation creator can save its default route. Other writable project members can choose a route for their own messages while the chat is open. The default chat also offers a message-level choice. A managed agent offers only the routes allowed by its owner. **Automatic route** uses the applicable fallback chain.

Click **Browse models** beside the route selector to search current models by ID or provider. OpenRouter lists eligible free model IDs and AI Horde lists chat models with active workers when the deployment leaves its model unpinned. Providers with a fixed approved model show that model and its catalog availability. The browser still offers configured routes when provider discovery fails. Catalog calls fetch metadata and consume no inference requests.

API clients create and list named conversations at `/v1/conversations`. Pass `conversation_id` to the existing `GET` or `POST /v1/session` endpoints, together with `project_id` for shared conversations. History returns the latest 15 turns. For earlier turns, pass the oldest returned turn ID as `before`.

Open **Integrations & Connectors → Capability inventory** to inspect available tools, approval and risk policies, and configuration health. Choose a user and scope to see why a specific capability is restricted. Existing adapter panels still manage their definitions and grants.

## Connect MCP servers

Install the optional SDK in the controller environment.

```sh
.venv/bin/python -m pip install -r requirements-mcp.txt
```

Set `ATLAS_MCP_HTTP_ENDPOINTS` to a JSON list of exact HTTPS endpoints, or exact literal loopback URLs for an MCP service on the controller host. Keep these endpoints dedicated to Atlas. Requests to unapproved destinations, public names that resolve to private addresses, and redirects fail closed. Add `mcp.read` if the deployment specifies `ATLAS_TOOL_PERMISSIONS` explicitly.

For stdio on Linux, install Bubblewrap, `prlimit` from util-linux, and libseccomp2. Use `ATLAS_MCP_LOCAL_PROFILES` to map each name to a dedicated read-only bundle and a fixed executable and argv. For example, set it to `{"inventory":{"root":"/opt/atlas-mcp/inventory","command":"/usr/bin/python3","args":["-I","/tool/server.py"],"env":["INVENTORY_TOKEN"]}}`. Keep the bundle in a deployment-controlled directory outside Atlas state. The server runs without networking or child processes and sees only the bundle, limited system runtime paths and temporary space. Preflight namespace availability from the service account. If initialization fails, use a supported host configuration or a dedicated approved Streamable HTTP endpoint.

Open **Integrations & Connectors → MCP connections** as owner. Add or import a configuration, supply dedicated credentials when needed, test discovery, enable the server and explicitly grant a read-only tool to a user or project. Imported configurations start disabled. Credentials stay encrypted and are never returned through management APIs. With **Tools** enabled in Chat, mention the intended capability or MCP server. Atlas uses a small catalog match and rechecks the grant when calling it. Review capability descriptions and results as external data. The owner can read resources and inspect prompts with up to eight advertised input fields. Discovery follows up to three pages and retains up to 24 entries per capability type. Refresh the catalog after a server changes its tools or prompts. For external actions and tools with unknown effects, choose **Ask every time** in the grant form. Add `mcp.call` if the deployment sets `ATLAS_TOOL_PERMISSIONS` explicitly. Enable **Tools** and **Run in background** in Chat to use the granted operation. The review shows the server target and arguments with no connection credentials. Atlas can cancel its local request. A remote server that accepted the call can still finish the effect, so verify the destination before making a new request. Interactive OAuth remains pending. Managed agents can receive separate read-only grants.

To reuse an exact approved call, the owner must select **Ask every time** and enable 24-hour reuse on a personal grant for a verified read-only MCP tool. The requester can then choose **Approve exact call for 24 hours**. A different argument, user or tool definition requires a separate approval. Open **Approvals → Reusable approvals** to inspect and revoke saved approvals. The controller keeps the existing authorization and review for project and high-impact calls.

For a remote MCP service that supports OAuth client credentials, set `ATLAS_MCP_OAUTH_ENDPOINTS` to a JSON mapping of exact approved resource URLs to exact token URLs. Keep the resource URL in `ATLAS_MCP_HTTP_ENDPOINTS` and restart the controller. In the dashboard select **OAuth client credentials** and enter `client_id`, `client_secret` and optional `scope` in the credentials JSON. Use a dedicated machine client that supports HTTP Basic at the token endpoint. Re-enter credentials if the deployment changes the token URL. Tokens are fetched per MCP operation and never saved. Interactive user-consent OAuth is unavailable.

For a legacy server, include the stream URL in `ATLAS_MCP_HTTP_ENDPOINTS` and map it to the exact same-origin message URL in `ATLAS_MCP_SSE_ENDPOINTS`. Restart Atlas and select **Legacy SSE** under **Remote protocol**. Preserve the trailing slash used by the server. Only an SDK session ID query is accepted on the pinned message endpoint. Refresh and regrant tools after changing the stored route. The same transport rules apply to imported configurations with type `sse`.

## Configure protected HTTP tools

On systemd installations, set `ATLAS_CUSTOM_HTTP_ENDPOINTS` in `/etc/atlas.env` and restart `atlas.service`. On other installations, set it in the controller environment. Use a JSON list of exact URLs, for example `["https://api.example.com/atlas/notify"]`. Use a dedicated endpoint and credentials. HTTPS endpoints must resolve to public addresses. Exact literal loopback endpoints can be explicitly allowed for a local service. Keep credentials out of URLs. If you set `ATLAS_TOOL_PERMISSIONS` explicitly, include `custom_http.call`. This feature uses standard controller dependencies.

Set `ATLAS_CUSTOM_HTTP_METHODS` to a JSON object mapping exact URLs to explicitly approved methods, for example `{"https://api.example.com/atlas/status":["GET"],"https://api.example.com/atlas/notify":["PATCH"]}`. Supported methods are GET, POST, PUT, PATCH and DELETE. Reserve GET for endpoints you have verified are read-only. GET takes an empty input object and sends no body or query. The original endpoint list continues to enable POST.

As owner, open **Integrations & Connectors → Custom HTTP tools**. Register an approved method and endpoint, define input and output schemas, enable the tool, and grant it to a user or project. Both schemas use this flat JSON Schema subset. String values are capped at 400 characters.

```json
{"type":"object","properties":{"message":{"type":"string"}},"required":["message"],"additionalProperties":false}
```

In Chat, enable **Tools**, then mention the tool or its purpose. For a write operation enable **Run in background** as well. The requester can review the exact URL and body and approve once or deny. Requests have a configurable timeout and bounded JSON responses. The optional Authorization header stays encrypted and is omitted from previews and activity. Keep the remote endpoint trusted because it receives the approved payload. If an accepted request loses its connection, the remote server may still apply the effect. Check the remote result before making a new request.

## Configure approved executables

The optional fixed-profile worker requires Linux user and PID namespaces, Bubblewrap with `--ro-bind-data`, util-linux `prlimit`, libseccomp2 and system Python 3. Install the distribution packages and grant the Atlas service account read access to each deployment-owned script. Use `sha256sum` to pin its exact contents. Put a JSON object such as the following in `ATLAS_EXECUTABLE_PROFILES` and restart the controller. For systemd deployments, edit `/etc/atlas.env` and restart `atlas.service`. Include `sandbox.run` if `ATLAS_TOOL_PERMISSIONS` is explicit.

```json
{"word-count":{"script":"/opt/atlas-tools/word-count.py","sha256":"<64 lowercase hex characters>","description":"Count words in supplied text."}}
```

The script reads a JSON object with a `text` field from standard input and prints one JSON object to standard output. The profile supports scripts up to 64 KiB and input up to 800 characters, subject to a 4 KiB wire cap. The sandbox allows 128 MiB address space, four CPU seconds, eight seconds of execution time, 4 MiB scratch space and 16 KiB output. It runs a single process without networking. Keep scripts and their deployment configuration under operator control.

Open **Integrations & Connectors → Approved executables** as owner. Test isolation, then grant the approved version to a user or project. In standard Chat, enable **Tools** and name the profile or describe its purpose. Regrant after updating a script and its digest. If the isolation check fails, verify the packages and namespaces as the service account. Atlas has no unsandboxed fallback. Fixed scripts return bounded JSON results. Fixed profiles run on the controller host.

The migration adds grant records to the current SQLite database. Use the existing [backup and upgrade workflow](#ubuntu-deployment) before updating. To disable these profiles, clear the variable and restart. Use a matching pre-upgrade backup if rolling back the database schema.

### Enable reviewed Python or shell

Set `ATLAS_PYTHON_SANDBOX=1` only on a trusted controller host after installing the same Linux isolation prerequisites. In **Approved executables**, select **python-sandbox**, test isolation, and grant the profile to the intended user. Ask for a calculation or Python processing in a private chat with **Tools** and **Run in background** enabled. Review the source inline before approving. The worker uses its own interpreter mount, a default-deny syscall policy, and the same CPU, memory, time and scratch limits as fixed profiles. It accepts up to 2,000 source characters and returns up to 16 KiB stdout. Results remain subject to the original chat and tool permissions. Clear the environment setting and restart the controller to disable the profile.

For single-process shell built-ins, install system dash and set `ATLAS_SHELL_SANDBOX=1`. Test and grant **shell-sandbox** independently. Review the exact shell source in a private background chat. Managed-agent chats require an additional owner grant under **Agents → Manage capability grants**. The same applies to reviewed Python and packaged scripts. A managed skill script requires the current skill grant for both the user and the agent. Pipes, background commands and subprocesses are unavailable because they require process creation. The reviewed shell environment is limited to its built-in commands.

#### Optional separate sandbox service

Run the same release on a dedicated Linux worker account with Bubblewrap, user and PID namespaces, util-linux, libseccomp2, system Python, and dash if needed. Share only a fresh dedicated `ATLAS_REMOTE_SANDBOX_TOKEN` between the two services. Start the worker with a dedicated environment and no controller database, provider keys or controller credentials.

```sh
uvicorn app.workers.sandbox_api:create --factory --host 127.0.0.1 --port 8910 --workers 1 --limit-concurrency 8 --no-access-log
```

For a separate host, publish only `/execute` through a TLS reverse proxy restricted to the controller. The worker accepts one task at a time. Configure the proxy to close its upstream connection when the controller disconnects. The hard worker deadline applies independently. Set `ATLAS_REMOTE_SANDBOX_MEMORY_MIB` on the worker to 128–512 MiB as needed. On the controller, set `ATLAS_REMOTE_SANDBOX_URL` to the exact HTTPS URL and configure the same dedicated credential. Literal loopback HTTP is supported for local qualification. Enable the Python or shell profile, test it, then grant the new profile revision. The controller enforces the normal approval, timeout and artifact limits. Closing a controller request cancels worker execution. To roll back, unset the remote URL and token, restart the controller, and test and regrant any local profiles you want to use.

For a comparison, attach datasets in the same private conversation. Reviewed source can request up to four file IDs and four output names. Read the listed file IDs, names and sizes before approving. Multi-input stdin is a JSON array of objects containing name and base64, limited to 256 KiB **after encoding**. Multi-output stdout is a JSON array of strings in approved order with PNG represented as base64. The entire response must fit 16 KiB. Upgrade the separate sandbox worker before using larger inputs.

To return a file directly in chat, ask the sandbox to print the result and save its stdout as a TXT, Markdown, CSV or JSON download. The review shows the exact filename. Atlas requires the existing file creation permission and applies the same text and chat storage limits as other generated files. For transformations, attach a file up to 256 KiB to the current private chat message and ask the sandbox to read it. The inline approval names the file and discloses when the separate worker receives it. The reviewed program reads the original bytes from standard input. Each source remains recoverable with the task until publication. For a small visualization, have the sandbox write raw PNG bytes to stdout and choose a .png filename. With the optional Pillow dependency, Atlas validates and re-encodes static PNGs up to 1024 pixels per side and 16 KiB. PNGs are served as authenticated downloads.

## Install assistant skills

As owner, open **Integrations & Connectors → Assistant skills**. Import a ZIP with a root `SKILL.md` and optional plain-text references or templates. Imported skills start disabled. Inspect the contents, enable the skill, and grant it to a user or project. If the deployment sets `ATLAS_TOOL_PERMISSIONS` explicitly, add `skills.read` to allow skill retrieval. Five bundled guides are available when Tools and that permission are enabled. Mention the relevant skill in chat to help Atlas match it, or choose one for the next message in the composer’s **Skill** menu. Atlas still loads the guide only when the assistant requests it.

A minimal `SKILL.md` uses this format:

```markdown
---
name: quarterly-review
description: Prepare a quarterly review from project notes.
---
Summarize decisions and link to the source notes.
```

The owner review also shows standard YAML metadata such as `license`, `compatibility`, `metadata.version` and `allowed-tools`. Tool and dependency declarations are informational. An optional assets directory can contain small static PNGs. Atlas normalizes them with Pillow within the existing archive limits. Owners can download them for review before enabling the skill. Chat uses authenticated download links tied to the current skill and scope. The controller uses PyYAML, installed with the existing requirements. An optional `required-permissions` field takes a comma-separated list of existing Atlas tool permissions. Those permissions must already be granted to the caller. Skill content is treated as untrusted. A package may also include short UTF-8 `.py` or `.sh` files directly under `scripts/`. They appear in the owner review and are never executed during import or enablement. In personal chat, explicitly select the enabled skill, turn on **Tools** and **Run in background**, and ask to run the script. The requester needs both the skill grant and the corresponding sandbox grant. Review the exact source to allow a call.

### Import a pinned Git skill

Maintain a bare Git mirror outside the controller's data directory. Fetch updates as the deployment operator, keep the mirror read-only to the controller service account, and choose a full commit ID. Install system Git and set `ATLAS_GIT_SKILL_SOURCES` in the controller's environment. For systemd, update `/etc/atlas.env` and restart `atlas.service`.

```json
{"quarterly":{"mirror":"/opt/atlas/skills.git","commit":"<full lowercase commit ID>","path":"skills/quarterly-review"}}
```

Omit `path` for a package at the repository root. Each selected directory must contain `SKILL.md` and can include bounded text references. The controller reads local Git objects, avoiding repository checkouts, network fetches and hooks. Symbolic links, submodules and unsupported file types are rejected. Supported skill scripts are stored as inert text.

In **Integrations & Connectors → Assistant skills**, choose **Import pinned Git skill**, select the approved source, and check the displayed commit. Open the imported skill to review its instructions and references before enabling it and granting access. An explicit replacement disables the new version and revokes the old grants. The current commit is recorded in the skill's owner view. The **Version history** panel keeps four previous packages and lets the owner restore one as a new disabled version. Review and regrant access after restoring. Git import uses the existing schema, and previously imported packages remain stored independently of the mirror. To disable new Git imports, remove the sources from the deployment configuration.

## Grant MCP tools and skills to managed agents

In **Manage Agents**, select the agent and open **Edit agent → Tools and limits**. Enable read-only MCP access or skill access, then save. Open **Granted tools and skills → Manage capability grants** and grant each approved tool or skill separately. For imported skills and MCP tools, each chat user also needs a personal grant in **Integrations & Connectors**. The user's installation restrictions and the agent's enabled permissions both apply. Built-in skills require the agent grant and the user's normal skill permission. Turn on **Tools** in a private managed chat. Users can select a granted skill in the composer or let Atlas match it to the request.

Changing a server definition or replacing or toggling a skill can mark the saved agent grant **Needs review**. Review the new definition and grant it again. Scheduled and autonomous execution keep their existing capability limits. For a protected MCP action, also enable **Allow MCP actions with approval** and choose the **Ask every time** grant on the agent and user. Use a background chat run and approve the exact request inline. For an HTTP tool or fixed executable, enable its corresponding agent permission, then grant the exact tool or profile under **Manage capability grants**. Each user still needs their personal tool or executable grant. HTTP writes require background chat approval. Managed chats remain private. Schemas 40 through 43 add grant records and modes during the normal upgrade and preserves existing accounts, conversations and grants.

## Manage Atlas agents

Open **Assistant → Manage Agents** as the platform owner. Create a private agent and set its name, avatar, purpose, identity, persona and shared knowledge. Choose a primary and fallback from enabled routes, or inherit installation ordering. Set the execution and output-token limits under **Tools and limits**. An agent may use clock, calendar and authorized attachment tools only within the caller’s existing grants.

Use **Visibility and publishing** to publish publicly to signed-in users or restrict to explicitly granted user IDs from **Team**. You can select a published public agent as the default for new browser chats. Users with chat permission can open an available agent from **Agent Directory** or the new conversation dialog. Existing histories stay assigned to the original assistant. When agent memory is enabled, users can save explicit `Remember:` notes and delete them in **Private memory**. Notes belong to the author and agent.

Use **Scheduled runs** to configure one recurring text prompt per agent. Read outputs in **Automations → Job queue**. A scheduled run sees the prompt and agent’s shared documents, with no user context or tools. Pause and stop the agent to cancel current work. Disable the schedule to stop background executions while keeping chat enabled. Experimental agents stay private. Event triggers, continuous autonomy, separate process sandboxes, custom skills and agent-scoped connector credentials are pending.

Schema 27 upgrades in place on startup. Use the usual single-worker deployment and keep the existing database and encryption key. No new environment variables are required.

## Run a cognitive agent

As owner, open **Assistant → Cognition** and select a managed agent. Authorize a concrete goal with a completion criterion, choose a priority and optionally select a dependency. Enable cognition. The server continues when you close the browser. Add new evidence to wake an idle goal. A criterion should be something the agent can judge from owner evidence, an observed managed-job status, or the enabled UTC and calendar tools.

Under **Settings**, choose model preferences and attempt limits, set the continuation interval and motivation values, and optionally observe terminal managed-job status. For completion notices, link the owner’s Discord account and enable Discord. Use **Edit learned profile** to curate interests and guidance for future cognition. The original agent identity and permissions are still configured in **Manage Agents**. Review model assessments and verified observations separately in the dashboard.

Use **Pause cognition** to retain checkpoints. **Disable cognition** discards pending decisions. **Emergency stop** pauses active goals and cancels the in-flight step. Resume paused goals individually. The service uses the existing single-controller deployment. On startup, schema 31 adds cognitive route reliability tables and preserves existing goals, workspace data and settings.

### Self-directed experimental agents

Create a private experimental agent in **Manage Agents**. Open **Cognition → Settings**, supply up to eight short approved public topics, and enable **Generate primary goals from approved topics**. Enable **Search approved public topics through SearXNG** if the installation has a search connector, and **Read and write private journal and research notes** to permit data-only files in the agent’s workspace. Enable evidence-linked lessons to carry inferred observations into later exploration. Then enable cognition. The worker can operate with the dashboard closed.

Atlas chooses a new approved topic when no higher-priority goal is runnable. Search uses the exact approved topic. The agent may write one research document and one journal per goal and read or revise those documents in its own SQLite workspace. The owner can inspect documents, search sources, inferred lessons and self-generated goals in Cognition, then revise, pause or abandon goals. Existing review-only workspace proposals remain available for owner-assigned filenames.

Provider errors schedule retries and daily resource exhaustion waits for the next UTC allowance. The activity feed distinguishes retries, configuration problems and loss of progress. External study material stays untrusted. Search returns snippets and sources through SearXNG. Atlas does not independently load or modify third-party pages.

**Cognitive route reliability** separates provider responses, valid decisions and actions Atlas actually committed. Search-dependent goal selection waits until the configured SearXNG connector can return usable public results. To qualify a real background cycle on a disposable database, configure an approved free NVIDIA or OpenRouter route and a working `ATLAS_SEARCH_URL`, then run `ATLAS_LIVE_COGNITION=1 .venv/bin/python -m pytest -q -s tests/test_live_cognition.py`. The test spends real provider quota.

### Tune cognitive inference

Open **Cognition → Settings** via owner search and expand the lightweight, primary or advanced inference limits for the selected agent. Each tier can set an output cap, a thinking mode and reasoning budget, an attempt timeout, and an overall deadline. A blank output cap inherits the managed agent’s output limit. An explicit tier cap applies only to cognition. The enabled provider’s output cap and the agent’s shared daily quota still apply. A blank attempt timeout inherits the routing policy. A tier can shorten that timeout. The overall deadline covers the entire inference, including any retries and fallback.

NVIDIA Nemotron 3.5 Lightning accepts up to 32,768 output tokens and defaults to 16,384 upstream. To use a larger total, set both the provider cap in **Model Providers** and the tier’s output cap, and ensure enough daily tokens remain for a fallback. Lightweight decisions disable thinking by default on supported routes. **Enable where supported** applies a reasoning budget to the pinned NVIDIA and Gemini routes, with room reserved for a final answer. Other routes use their own provider behavior.

Check **Activity timeline** for the route and sanitized outcome of a failed attempt. Output truncation, an empty final answer, invalid JSON, an invalid decision, provider errors and deadlines are shown separately. Older settings load with defaults. No schema migration or new environment variables are required.

### Review a cognitive workspace write

Open **Cognition → Settings** via owner search and enable **Allow workspace proposals for review** for the agent. Authorize or revise a goal with a single workspace filename, such as `release-notes.md`. Atlas accepts flat `.txt`, `.md`, `.csv`, and `.json` names. The agent can prepare a draft when cognitive execution and the existing file proposal grant allow it.

Open the draft under **Agent workspace → Write proposals**. Compare the original and proposed text, then approve or decline it. Approval writes only to the selected agent’s workspace. If the file changed after drafting, revise the goal and review a fresh draft. Reviews expire after 24 hours. Approved documents are available to the owner for download or removal. Schema 29 adds no configuration variables.

## Agent requests

Send the following JSON to the same authenticated `POST /v1/chat` endpoint. Plain chat remains the default.

```json
{"use_tools": true, "messages": [{"role": "user", "content": "Call utc_now, then use offset_date to find the date seven days later."}]}
```

The model selects registered tools using native function calls. The executor validates each call against the server's grants and its Pydantic argument schema, then sends the result back to the model. It carries the assistant calls and their matching results together across provider fallback. Within one request, repeated calls with equivalent validated arguments reuse their first outcome. An independent HTTP request starts a fresh execution.

The owner can set ceilings in **Assistant Settings → Installation defaults → Tools & limits → Controller execution limits**. The default interactive limits are eight model turns, ten requested calls and 180 seconds. The background defaults are 24 model turns, 32 calls and 300 active seconds. Tool-specific and route-specific limits can further narrow the controller policy. A batch that exceeds the remaining budget is rejected before execution. Tool errors are available to the model for recovery. Budget exhaustion returns HTTP 422 and a task deadline returns HTTP 504 on synchronous endpoints. Browser runs surface failures inline.

### Tool access

Each tool-enabled request gets the tools allowed by the operator's grants, the caller's role and the configured integrations. Atlas rechecks the caller's role and project membership at dispatch. Viewers can read session history.

| Tools | Grant | What the model can do |
| --- | --- | --- |
| utc_now, offset_date | clock.read, calendar.calculate | Read UTC time and add days to a date |
| file_list, file_read | files.read | List up to 100 files and read UTF-8 text up to 16 KiB in the current workspace |
| file_create | files.create | Create a new text file in the personal workspace from the browser chat flow without a review |
| file_write | files.propose | Propose a new file or an edit of up to 3,500 characters |
| github_repository | github.read | Look up metadata for one public repository on api.github.com, subject to GitHub's anonymous API limit |
| web_search | web.search | Query the operator's SearXNG endpoint and return up to five titles, links and snippets |
| system_info | system.read | Owner/admin only. Read the OS family, architecture and Python version |
| terminal_diagnostic | terminal.diagnostic | Owner/admin only. Run one of two fixed diagnostics, architecture or uptime in seconds |

Private chats have a per-user workspace. Project members share that project's workspace. Atlas derives the directory from the authenticated identity and project and stores files under `workspaces/` beside the database. Include this directory in backups and preserve the database filename when restoring. Model-supplied filenames are flat and use the extensions .txt, .md, .csv or .json. File access rejects links and special files.

**Approve a file in Chat.** When Atlas proposes an existing-file edit or shared workspace write, open **Review change**, inspect the text and choose **Approve once** or **Deny**. The in-flight chat continues with the decision. The separate Approvals page shows requests across your work. The controller must still be running the chat. Stop, timeout or restart ends the wait. Owners can grant or withhold permission for new personal files through `files.create` and installation tool restrictions. Add the grant explicitly if your deployment sets a custom `ATLAS_TOOL_PERMISSIONS` list. The grant covers only new personal files. Authorized file reads, search, calculations and downloadable artifacts run without an extra approval.

**Review through an existing client.** Synchronous session and Discord responses include `write_proposals` IDs. Using the same user's bearer token:

1. List pending items with `GET /v1/write-proposals` or inspect one with `GET /v1/write-proposals/{id}`. The detail includes the exact filename, proposed text, original text for edits, and destination project.
2. Submit `POST /v1/write-proposals/{id}/decision` with `{"approve":true,"confirm":true}` to create the reviewed file. Set `approve` to false to decline.
3. Read the result in a subsequent tool-enabled chat. Approval expires after ten minutes. Repeating a successful approval returns its recorded result. Creation cannot overwrite different content. For edits the model must request `replace_existing=true`. Atlas captures the original text for review and rejects conflicting changes with HTTP 409. Proposal content and decisions persist in the owner-readable SQLite database.

**Manage GitHub metadata.** In **Integrations → GitHub**, the installation owner can disable or restore the public repository lookup tool. Owners and administrators can test the configured connection with a lookup of the public `github/docs` repository. Atlas uses the anonymous GitHub API and reports rate limits. Restoration removes the installation restriction and still requires the server’s `github.read` grant. Personal and project tool restrictions also apply to agent calls.

**Read public webpages.** Set `ATLAS_WEB_FETCH_HOSTS` to comma-separated exact HTTPS hostnames and restart Atlas. In **Assistant Settings → Tools & limits**, use **Read approved public webpages** to restrict the tool for an installation, user or project. Managed assistants also need that grant in **Manage Agents**. In Chat, turn on **Tools** and ask to read an approved page URL. Fetch supports standard HTTPS URLs without query strings, credentials or fragments. It reads public HTML and plain text without signing in or executing scripts. Pages may redirect twice within the same host. Removing the host list and restarting disables the tool.

**Manage web search.** Set `ATLAS_SEARCH_URL` to a trusted SearXNG base URL or its exact search endpoint and restart Atlas. Use HTTPS or loopback HTTP. Add `json` under `search.formats` in SearXNG’s `settings.yml`. To allow ordinary and managed chat search to fall back after a rate limit, network failure, transient server error or timeout, set `ATLAS_SEARCH_FALLBACK_URL` to a separate trusted SearXNG endpoint. Both endpoints may receive the approved search query. Atlas uses at most one request per endpoint within a combined ten-second deadline. In **Integrations → Connections → SearXNG**, owners and administrators can test the connector with a fixed public query. The dashboard reports access, JSON, rate limit, connection and engine failures. The installation owner can disable or restore web search.

For managed chats such as Blaze, the owner enables **Manage Agents → Tools and limits → Search the web through SearXNG**. Then turn on **Tools** in Chat and ask for a search. Atlas applies the installation and scoped tool restrictions and sends the selected query to the configured endpoint. Cognitive research continues to use its separate owner opt-in and approved topics.

**Linux diagnostics.** The Ubuntu controller uses glibc and the system `libseccomp2` package. Each diagnostic starts a short-lived isolated Python subprocess with an empty environment, closed inherited descriptors, CPU and address-space limits, and a seccomp allowlist installed before observing the diagnostic. The child gets a fixed operation name. Missing sandbox support causes the call to fail. The API exposes no shell endpoint.

## Team and project sessions

The controller token authenticates the initial owner until ownership transfers. Keep it with the operator. Use the authenticated local `/docs` explorer to provision the team. Management requests require `"confirm": true`. Atlas logs the actor, action, subject and time in the same transaction as the change.

1. Call `POST /v1/users` with `{"name":"Alice","role":"member","discord_id":"123456789012345678","confirm":true}`. Substitute the actual Discord user ID or omit the field for API-only users. Give the returned bearer token privately to that user. Atlas stores only its SHA-256 digest.
2. Call `POST /v1/projects` with `{"name":"Engineering","confirm":true}`. Include the optional string `discord_channel` to bind one Discord channel to this project. The creator becomes its first member.
3. Add a user with `PUT /v1/projects/{project_id}/members/{user_id}` and `{"enabled":true,"confirm":true}`. Set `enabled` to false to remove access.
4. With the user's token, call `POST /v1/session` with `{"prompt":"Summarize our discussion"}` for private chat. Include `project_id` to use a shared project session. Set `use_tools` to true for tool access. `GET /v1/session` and `GET /v1/session?project_id=...` return the latest 15 completed turns. `GET /v1/projects` lists the caller's projects.

| Role | Capabilities |
| --- | --- |
| Owner | Provision all roles, change roles, create projects, manage membership, view the latest 100 administrative audit entries at `GET /v1/team/audit` |
| Admin | Provision members and viewers, create projects and manage membership on projects they created |
| Member | Chat privately or in joined projects, use enabled tools |
| Viewer | Read own private session and joined project histories |

The owner and admins can chat. Reading project history requires membership for every role. Change a user's role through `PUT /v1/users/{user_id}/role` with `{"role":"viewer","confirm":true}`. `GET /v1/me` returns the authenticated identity. The controller owner is reserved.

Session prompts and replies persist as plaintext in the owner-readable SQLite database. Atlas sends the last 15 scoped turns alongside the new prompt. Private sessions are keyed by user and project sessions by project. Per-session requests are serialized within the single controller process, and each prompt/reply pair is written atomically. Protect backups as conversation data. The stateless `/v1/chat` endpoint continues to store request metadata only.

## Memory

In a private or project session, send `Decision: Cedar releases use Thursday builds`. After the turn succeeds, a later question such as “When do Cedar releases build?” retrieves the decision even after it leaves the 15-turn history. The Discord command uses the same session service. Accepted markers at the start of a message are `Remember:`, `Preference:`, `Decision:`, `Result:` and `Summary:`. Atlas saves the text following the marker, up to 2,000 characters. Ordinary turns stay in session history. Previous transcripts are not backfilled.

| Scope | Who can read | Who can save | Used in model context |
| --- | --- | --- | --- |
| Personal | Author only | Members, admins, owner | Author's private sessions |
| Team | All registered users | Admins and owner via explicit API write | Private and project sessions |
| Project | Current project members | Current project members with write access | Sessions for that project only |

Use the authenticated API to manage notes directly:

- `POST /v1/memories` with `{"scope":"team","kind":"decision","content":"Cedar releases use Thursday builds"}` saves a note and returns its ID. Exact duplicates by the same author, kind and scope return the original ID. For a project note, include `project_id`.
- `GET /v1/memories?scope=team&q=Cedar` searches team notes. Omit `q` to list recent notes. Scope defaults to personal. Set `limit` between 1 and 50.
- `DELETE /v1/memories/{id}?confirm=true` removes an authored note and its search entry when the caller still has write access. Transcript history, prior replies and backups have separate retention.

SQLite FTS5 ranks lexical matches. Each session prompt can retrieve up to four notes across its allowed scopes. Memory lookup and extraction run locally in the controller. Selected notes travel to the configured free provider as user-authored context. The stateless chat endpoint bypasses memory. The SQLite build must include FTS5 for schema version 3.

## Discord

Install Discord dependencies with the Atlas service’s Python and restart the service. If the running controller is missing those packages, **Integrations → Discord** shows the exact interpreter and requirements path for that installation. During connection attempts the dashboard reports authentication, command synchronization and gateway state. A reconnect request starts an asynchronous connection attempt. Wait for **Connected** and use the displayed diagnostics or `journalctl -u atlas` if it fails. In **Settings → Integrations → Configure Discord**, enter the bot token and enable Discord. The token is encrypted at rest. Leaving the token field blank retains the existing credential. **Reconnect Discord** restarts the local gateway client and **Refresh status** shows the observed state. **Restore deployment settings** clears the saved override and returns to DISCORD_BOT_TOKEN if configured.

Install the optional gateway dependency on the controller and set `DISCORD_BOT_TOKEN` in the service environment or local `.env`. Development dependencies already include it for adapter tests.

```sh
.venv/bin/python -m pip install -r requirements-discord.txt
```

Create a bot application in the Discord Developer Portal and install it in your server with the bot and application-command scopes. Enable direct messages where needed. Slash commands are the default and remain available in every message mode. Atlas does not require Discord’s privileged Message Content intent. Atlas registers `/atlas` when the configured bot connects. The command defers its response while processing. A bot DM uses the mapped user's private session. Running the command in a bound guild channel uses the shared Atlas project history and sends the answer ephemerally to the caller. Other project members can retrieve the shared history with their own credentials. Unmapped users and unbound guild channels are denied. `GET /health` includes Discord gateway status when enabled.

In **Integrations → Discord → Configure Discord**, select **Slash commands and direct messages** to accept ordinary text DMs from mapped members. Select **Direct messages and linked-channel mentions** to also accept an explicit bot mention in a linked project text channel. The author must have Atlas access to that project. Atlas sends those answers privately by DM. If Discord blocks the DM, use `/atlas` in the linked channel for an ephemeral response.

For ordinary messages, Atlas uses the same private or project history as `/atlas`, displays typing while processing, and splits long replies at line or word boundaries where possible. Use text in ordinary messages. Tools and job submission remain available through slash commands. The bot ignores other bots, webhooks, group DMs and unsolicited guild messages. Unknown DM users get account-linking guidance.


### Link or revoke a Discord account

1. Sign in to Atlas and open **Account settings → Discord account**.
2. In Discord, enable Developer Mode under **Settings → Advanced**, open your profile and choose **Copy User ID**. Enter that ID in Atlas and generate a code.
3. Within 10 minutes, open a direct message with the Atlas bot and run `/atlas_link` with the code. Refresh the link status in Atlas after the bot confirms.
4. Use **Disconnect Discord** in account settings to revoke your link or **Cancel link code** to cancel an outstanding request. Owners and administrators can revoke eligible links from **Team**. Only owners can revoke another administrator’s link.

The code is single-use and is bound to the Discord ID entered when it was created. Atlas stores only its hash. Linking keeps your Atlas identity, role, project access and existing history. Existing operator-provisioned Discord mappings remain valid. The web dashboard now directs existing users through the verified linking flow.


## Background jobs and schedules

Submit an authenticated `POST /v1/jobs` with `{"prompt":"Prepare a short release checklist"}`. Atlas returns HTTP 202 and a job ID immediately. The task continues after the client disconnects. Use `GET /v1/jobs/{id}` for progress, status, attempt and tool counts, final result, and any file proposals. `GET /v1/jobs` lists the caller's latest 100 visible jobs. `POST /v1/jobs/{id}/cancel` cancels queued, running or waiting jobs. Repeating a cancellation is safe.

- Supply `run_at` as a UTC Unix timestamp in seconds to defer a job. Omit it for immediate execution.
- For recurring work, send the same body plus `interval_seconds` (minimum 60) to `POST /v1/job-schedules`. Each occurrence has a separate job ID. When the controller comes back after downtime it creates one overdue run and advances to the next interval. `GET /v1/job-schedules` lists the caller's schedules. `POST /v1/job-schedules/{id}/stop` stops future occurrences. Cancel any existing jobs separately.
- Jobs default to private, single-prompt agent requests. Set `project_id` for project memory and workspace access. Results belong to the requester. Atlas checks current role and project membership on execution and reads. Background agent context includes relevant scoped notes. Job prompts and replies live separately from conversation history.
- Set `use_tools` to enable the same permission-controlled registry as interactive chat. When a file tool needs approval the job enters `waiting_approval` and yields its execution slot. Review the proposal through the file approval API. Atlas resumes the saved model turn after approval, rejection or proposal expiry, subject to the overall deadline. Cancelling or failing a job closes its pending proposals.
- Set `notify_discord` to true for a linked Discord account and configured bot. The bot sends the owner a status-only DM on completion or when a file proposal needs review. The Discord `/atlas_job` command queues a task with this option enabled. Delivery retries up to four times. A crash between sending and recording delivery can duplicate a notification. The authenticated job endpoint remains the source of truth.
- States are `queued`, `running`, `waiting_approval`, `succeeded`, `failed` and `cancelled`. Jobs store their inputs, checkpoints, tool outcomes and results in the owner-readable database until archived by the operator. A cancellation stops further local work and fences result publication. A provider may already have received an in-flight request.

One APScheduler timer checks SQLite once per second. One background agent runs at a time on the single-process controller. SQLite holds the authoritative schedule, queue and deadlines. Tool batches are checkpointed and dispatched through a persistent per-job journal. Recovery reuses recorded tool outcomes. If the controller stopped after reserving an invocation but before recording its outcome, Atlas reports a tool failure to the model and suppresses re-execution. Time and call budgets span retries and approval waits. A provider call interrupted before its reply is saved may consume another free inference on recovery.

### Optional worker VPS

The worker polls an authenticated internal API for the fixed `text_stats` operation. Submit `{"kind":"text_stats","prompt":"Text to count"}` to get word, line and character counts. Model routing and tool-based agent jobs run on the controller. The remote runner needs the worker credential and controller address only. Each claim has a 30-second lease. Another worker can reclaim abandoned work up to three attempts within its job deadline. Late results cannot replace a newer result or a cancellation.

Generate a distinct shared secret with `openssl rand -hex 32` and configure `ATLAS_WORKER_TOKEN` privately on both machines. Restart the controller. From the worker, use a private TLS endpoint or an SSH tunnel to the controller's loopback port. For example, `ssh -NT -L 18000:127.0.0.1:8000 user@controller` establishes the tunnel. Keep the internal API on the private network.

From a copy of the repository on the worker:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-worker.txt
# Supply ATLAS_WORKER_TOKEN via the worker's private environment.
ATLAS_CONTROLLER_URL=http://127.0.0.1:18000 .venv/bin/python -m app.workers.remote
```

The optional `scripts/atlas-worker.service` unit expects the worker code and virtual environment under `/opt/atlas` and both connection settings in a mode-600 `/etc/atlas-worker.env`. An operator-managed tunnel or private TLS route must be available before starting the worker. Without a worker credential the internal API rejects calls and remote job submission returns HTTP 503.

## Administrative dashboard

Open the dashboard and sign in. Members can open chat and select an authorized project. Owners and admins also see operational views. FastAPI serves the HTML, JavaScript and CSS directly.

| View | Operations |
| --- | --- |
| Overview | Seven UTC days of interactive request volume, success rate, background queue size, recent requests, SQLite mode, uptime and integration configuration |
| Team & projects | Invite members, provision API credentials, display the new token once, create projects and manage project membership. The owner can also assign roles. Admins manage the projects they created |
| Providers | Configure, discover, test, enable or disable free routes. Reorder configured providers and change per-request output token limits. Review and confirm to apply changes to new model calls |
| Jobs | Inspect background run state, attempts and turn/tool counts. Job inputs, checkpoints and results remain available only through their existing scoped APIs |
| Logs | Browse request outcomes and durations. Owners can also review the latest 100 administrative audit entries |

Use Refresh for a new snapshot. The activity chart counts interactive requests, not individual model attempts or background jobs. Provider eligibility reflects the router's cooldown timer. Worker access reports credential configuration rather than worker connectivity.

Browser-managed provider settings take precedence over environment defaults. The controller applies changes to new calls and records configuration changes in the administrative audit. SQLite stores encrypted provider keys. Back up the owner-readable `<database>.key` file securely alongside a consistent SQLite backup and restore both together with owner-only file permissions.

## Configuration

Environment variables override the repository-root `.env` file when started there. Restart the process after editing configuration.

| Variable | Purpose and default |
| --- | --- |
| ATLAS_API_TOKEN | Optional for new installations. Existing token-based installations require their original controller bearer token, at least 32 printable non-space ASCII characters |
| NVIDIA_API_KEY | Bearer credential for NVIDIA NIM |
| OPENROUTER_API_KEY | Bearer credential for OpenRouter |
| ATLAS_PROVIDER_PRIORITY | Ordered comma-separated providers, default `nvidia,openrouter`. Omitted providers and providers without keys are disabled |
| NVIDIA_BASE_URL | HTTPS API base, default `https://integrate.api.nvidia.com/v1` |
| NVIDIA_MODEL | Default `nvidia/nemotron-3.5-lightning-30b-a3b`. Free NVIDIA developer prototyping endpoint |
| OPENROUTER_BASE_URL | HTTPS API base, default `https://openrouter.ai/api/v1` |
| OPENROUTER_MODEL | Default `openrouter/free` |
| NVIDIA_MAX_TOKENS, OPENROUTER_MAX_TOKENS | Positive integer output limit per request, default 1024 each. Set this to bound response length |
| ATLAS_TOOL_PERMISSIONS | Comma-separated grants from the tool access table. The default enables all listed grants, subject to role and integration configuration. An empty value disables tools |
| ATLAS_SEARCH_URL | Optional operator-managed SearXNG search URL. Empty disables web search |
| ATLAS_SEARCH_FALLBACK_URL | Optional distinct SearXNG fallback. Requires a primary URL |
| ATLAS_WEB_FETCH_HOSTS | Optional comma-separated exact public HTTPS hostnames for chat webpage retrieval |
| ATLAS_WORKER_TOKEN | Optional shared internal worker credential, distinct from the owner token, minimum 32 printable non-space ASCII characters |
| ATLAS_CONTROLLER_URL | Worker-side private HTTPS base URL or loopback HTTP tunnel |
| ATLAS_JOB_TIMEOUT_SECONDS | Background wall-clock budget starting at first claim, default 300, range 1–3600 seconds |
| ATLAS_JOB_MAX_TURNS | Initial model-turn limit across background attempts, default 24, range 1–32 |
| ATLAS_JOB_MAX_CALLS | Initial tool-call limit across background attempts, default 32, range 1–64 |
| ATLAS_DB_PATH | SQLite file, default `data/atlas.sqlite3`. Relative paths resolve from the working directory |
| DISCORD_BOT_TOKEN | Optional Discord gateway credential. Leave empty for API-only operation |
| ATLAS_LIVE_TESTS | Set to `1` only when running the opt-in provider tests |
| ATLAS_LIVE_IMAGE_MODEL | Specific OpenRouter `:free` vision model for the optional image test. Set it in the shell |

Environment configuration uses the listed endpoint and model for each provider. The browser also accepts OpenRouter model IDs ending in `:free` at the official endpoint. OpenRouter selects among free models. NVIDIA uses the catalog’s free hosted prototyping endpoint. Each endpoint receives its own key and the full conversation. Enabling both providers authorizes sending the same conversation to either one during fallback.

## Routing and storage

The router consumes a small provider protocol. NVIDIA and OpenRouter have independent credentials, models, and cooldowns and share one adapter for their common chat-completions format. Each attempt has a 15-second deadline. Transient server, timeout, and transport failures get up to two retries with 250 ms and 500 ms backoff. Rate limits, explicit retry delays, credential failures, and malformed replies move immediately to the next configured provider. An upstream input rejection returns HTTP 422. Exhausting the eligible providers returns HTTP 503 with an X-Request-ID header. Retries after ambiguous network failures can incur additional free quota consumption.

Cooldowns last at least 30 seconds, or five minutes for credential and billing failures. A longer Retry-After extends the cooldown. A new request can probe the preferred provider after expiry. Health state is process-local. The health endpoint checks database access without using inference quota. Warning logs include request ID, provider, attempt and failure category.

SQLite starts in WAL mode and applies the versioned migration transactionally under a write lock. Request rows contain timestamps, IDs, outcomes, selected provider/model on success, and duration. The request ledger excludes message bodies, replies and keys. The separate session table stores explicitly scoped conversations. Rows accumulate until an operator archives or removes them. Use SQLite's backup API or CLI backup command for a consistent online backup.

## Revisions and saved files

For a repeatable Linux capacity check, use `MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 python scripts/check_document_capacity.py` with the optional document requirements installed. This starts a disposable controller with a 512 MiB address-space limit per process. It does not use the production database. See [resource observations](DOCUMENT_AUDIT.md#resource-observations) for measured results and the separate optional LibreOffice test.

Use **Rename folder** to update a folder label without moving its contents. **Resize image** creates a PNG or JPEG copy with a longest edge between 32 and 3200 pixels, without enlarging the original. JPEG composites transparent pixels onto white. Image workers accept static sources up to 16 megapixels.

Uploads show transferred bytes as a percentage. Wait for the saved confirmation. If a connection drops after transfer, check Files or the chat before retrying. Reopening Files reconnects to active work in the selected library. **Retry file task** rechecks eligibility and source access after a cancellation or failure. It cannot republish a completed task. After three claimed starts, select the source files again if needed.

The short chat file tool also generates YAML, plain data XML and static HTML using formatting tags without attributes. PDF reports accept the same titled sections, text, bullets and rows as Word, with up to six columns and repeated table headings. These reports use Western text fonts.

### Optional readers and conversion

- Install `requirements-documents.txt` for structured reports, image previews and YAML support. For ruled PDF table detection also run `python -m pip install -r requirements-pdf-tables.txt`. The controller imports these packages on demand. Restart after updating dependencies.
- In chat enable Tools and ask for indexing. JSON and YAML use key paths, XML uses element locations, and Markdown and HTML use headings. The structured parser accepts up to 4 MiB and rejects YAML aliases, duplicate mapping keys and XML declarations of entities or DTDs. Ask for statistics on an indexed CSV, TSV or named worksheet, including exact filters and ranked rows. Formulas are excluded from totals. Incomplete indexes cannot produce totals.
- Ask for OCR on scanned PDFs or table extraction on ruled pages. OCR is limited to image-only pages among the first three. It requires Linux user namespaces, `bubblewrap`, `poppler-utils`, `tesseract-ocr` and English data at the distribution defaults. Table detection covers the first ten pages. Request both options together to keep both projections. Verify OCR and inferred tables against the original. PDF metadata and document text are untrusted.
- Select a Word document or presentation and a PNG or JPEG together to **Append image**. Word adds it at the end. PowerPoint adds a new slide. Size is limited to 16 megapixels and a 1600-pixel preview edge. Embedded objects, macros or external relationships can prevent processing.
- For optional Word and PowerPoint conversion install a self-contained, trusted LibreOffice distribution and set `ATLAS_OFFICE_ROOT` to its absolute directory containing `program/soffice.bin`. Keep it read-only to Atlas and free of secrets. Linux Bubblewrap, util-linux, dash, Poppler utilities, fontconfig and fonts are required. The renderer is off by default. **Convert to PDF** exports a layout-based copy. **Render slide** produces a PNG for the specified slide. **Preview** opens an image derivative or a text projection of Office and PDF files up to 8 MiB.
- For XLSX, **Convert to PDF** uses ReportLab to list worksheet rows and cell addresses with formula status. It omits graphics and styles, accepts up to 512 sections and 60,000 Western text characters, and never executes formulas.
- To qualify a disposable renderer set `ATLAS_TEST_OFFICE_ROOT` to the same trusted location when running `python -m pytest tests/test_library_jobs.py` and `python scripts/check_chat_browser.py`. Unset the controller variable to disable rendering. Drain jobs before rolling back and restore the matched release and backup.

### Generating reports

Ask for a structured report with titled sections, a Word table and bullets, a workbook with a tab per section, or PowerPoint slides with speaker notes. The file tool accepts `ATLAS-REPORT/1` on its own first line followed by a JSON object. Example for XLSX follows.

```text
ATLAS-REPORT/1
{"title":"Quarterly results","sections":[{"title":"Sales","rows":[["Team","Units"],["North",12],["West",8]],"chart":true,"total":true}]}
```

Up to 12 sections share the short file tool's content limit. Numeric two-column charts use the first column as labels. Only Atlas writes the optional SUM formula. Recalculate it in a spreadsheet application. All user-provided strings remain data. Simple TXT, CSV and blank-line-separated slide inputs still work.

Install optional libraries with `python -m pip install -r requirements-documents.txt` on the POSIX controller. Rebuild the dashboard and restart Atlas. No new migration beyond schema 57. Drain or cancel outstanding library jobs before downgrading to a controller that predates library job dispatch.

In **Files**, select PDFs in order and use **Assemble PDF**. Enter page numbers or ranges per file, or leave blank for all pages. Up to ten files, 100 output pages and 24 MiB input and output, subject to configured upload limits. Annotations and interactive form fields are omitted. To split a file, repeat with different page selections.

Select one DOCX, PPTX or XLSX and choose **Edit a copy**. Exact text matches must fit a single text run. For spreadsheets specify an existing worksheet and non-formula cell. New values are text. Recalculate dependent formulas externally. Package limits apply, including 4 MiB per member. Embedded objects, macros and signed packages can prevent editing. Keep trusted originals and inspect results. Repackaging is not sanitization.

These operations continue after closing Files. Check Jobs for completion after reconnecting. Cancel before publication. To retry a failed operation, select the sources again.

In **Files**, choose a personal or project library and create a folder or select **Unfiled**. Upload into the selected folder or choose up to 50 items on the current page to move, copy, delete or package. Only empty folders can be deleted. Folders are one level deep. Operations stay within the selected library.

For ZIP interchange use distinct supported filenames, up to 4 MiB each and 24 MiB total. Select a single ZIP to extract stored or deflated files. Nested paths, nested archives, links, encrypted entries and excessive expansion are rejected. Upload and storage limits still apply. Batches finish together or roll back together. Check the destination after a lost response before starting a fresh batch.

On a generated file, open **File actions → Revise in chat**. Atlas attaches a copy to the composer and enables Tools. Add your instructions and send. Outputs retain their parent ID and show the next version number. Each distinct revision source uses a slot in the chat’s 16-attachment limit. Rich documents may need indexing and a compatible model. Check the new download before relying on its formatting.

**Save to personal files** and **Save to project files** make independent copies in the chat's scope. Project members can access shared copies. Deleting a chat keeps saved copies. In **Files**, choose the scope, upload one or more files, search, sort, rename, download or delete. Each upload commits separately. Cancelling leaves earlier completed uploads available. The small editable workspace remains separate.

Back up the SQLite database, key and workspace together. Build with `npm run build --prefix frontend` and restart the matching controller to apply schema 57. No additional services or variables are required. Roll back using the matching pre-upgrade backup and prior release. Preserve later uploads separately before restoring.

## Document retrieval and chat files

With Tools enabled and file access granted, ask Atlas to index an uploaded CSV, TSV, PDF, Office file or safe ZIP. Ask for a PDF page, slide, worksheet row or a numeric summary by column. For delimited numbers specify the header and any exact text filter. Summaries require a complete index and accept plain decimal notation. Check missing and unsupported counts before using results. Formula caches can be stale. Atlas does not recalculate workbooks.

Generated file cards show the byte size and download link. Text previews are limited to 256 KiB. Install the optional libraries with `python -m pip install -r requirements-documents.txt`, build with `npm run build --prefix frontend`, and restart the controller. Older indexes keep their original locations. Upload a new copy to index with the new reader.

## Accounts and ownership

Invite members from Team & Access Control. Public registration is off by default. To enable it, configure account email, then open Registration policy and set the signup limit. Deleted accounts free capacity. In Account Settings → Security, enroll an authenticator and store the eight one-use recovery codes privately. Resetting a password keeps the second factor in force.

To transfer ownership, verify the recipient’s Atlas username with them. They need an active password account. A token-only owner should export private data first because the deployment credential will be permanently retired and that account will lose access.

1. Open **Account Settings → Security**. Enter the username and confirm with your current password or legacy deployment token, plus your second factor if enabled. Choose **Offer ownership** and stay signed in.
2. Ask the recipient to finish or cancel active chats and jobs, open **Account Settings → Security**, and accept with their own password and any enabled second factor. The offer expires within 15 minutes. Either side can cancel before acceptance.
3. Both users must sign in again. The previous owner becomes a member. Both lose old API tokens, Discord links, pending account links and reusable approvals. The new owner must review disabled schedules before re-enabling them. Remove the retired ATLAS_API_TOKEN from deployment settings and update clients that used it.

Account Settings → Privacy and data prepares a private archive up to 128 MiB. Account deletion requires the account password and any enabled second factor, and immediately disables access. Shared project data retains an anonymized author reference. File removal may resume after restart. Retained backups remain subject to the operator’s retention policy.

In Team & Access Control, the owner can configure Account email and send a test message. Gmail and Zoho relays are allowed by default. Use TLS on 465 or STARTTLS on 587, an app password, and your exact trusted Atlas public origin for email links. To use another relay, set `ATLAS_SMTP_HOSTS` to exact hostnames and restart. Members can verify email in Account Settings and request password recovery from the login screen.

For installations without SMTP, the owner can create a 15-minute recovery link for an active password account in Team & Access Control. Share it privately. Using a link rotates the account password and ends browser sessions. The installation owner is protected from Team suspension and recovery actions.

Configure browser expiry with `ATLAS_SESSION_HOURS` and `ATLAS_REMEMBER_DAYS`. The defaults are 12 hours and 30 days. Remember Me opts into the longer lifetime. Personal Account Settings can update profile details, change the password and revoke browser sessions.

## Verification

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
ATLAS_LIVE_TESTS=1 .venv/bin/python -m pytest -q tests/test_live.py
```

The ordinary suite uses the real application lifecycle, temporary SQLite files and an HTTPX test transport. It checks request formatting, authorization, context preservation, provider failures, retries, cooldowns, restart persistence and schema compatibility. The opt-in command sends a small free-model request through the API for each configured account independently. The live suite also checks that a model calls both tools in one task. Both accounts and both tool grants must be configured for the full suite.

## Ubuntu deployment

Use one Uvicorn process on the controller. HTTPX shares a bounded connection pool across requests. SQLite uses one connection and one background thread. Inference runs on the providers. Disk consumption scales with request count. The systemd unit binds to loopback and caps concurrent connections/tasks at 32. Use an SSH tunnel for remote access or configure a TLS reverse proxy with request-body and rate limits before exposing the API.

### Fresh systemd installation

Use a reviewed checkout of the intended branch. Install Python 3.12 with venv, Node 20.19+ or 22.12+, Git, curl and systemd. The installer reports the linked SQLite version and available resources. The service uses one Uvicorn process and installation claim setup.

```sh
./scripts/deploy.sh check
sudo ./scripts/deploy.sh install --discord
curl -fsS http://127.0.0.1:8000/health
```

Omit `--discord` for API-only use. Add `--worker` to install optional worker dependencies or `--mcp` to install the MCP SDK. Optional installations carry forward on installer-managed updates. The worker is a separate service with its own configuration. The installer keeps releases under `/opt/atlas-managed`, writes a mode-0600 `/etc/atlas.env`, and stores Atlas state under `/var/lib/atlas`. Set any additional configuration in `/etc/atlas.env` and restart `atlas.service`.

### Update an installer-managed service

From the tracked checkout, review the commits and fast-forward the branch before updating.

```sh
./scripts/deploy.sh check-updates
git merge --ff-only '@{upstream}'
sudo ./scripts/deploy.sh update
```

The updater prepares the new dependencies and frontend before the maintenance window. It stops Atlas, archives the state directory and saves the unit and environment in a root-only directory printed by the script. After switching releases, the service applies migrations at startup and the updater checks both health and the dashboard. It retains prior releases and backups. Keep adequate space for both builds and the state archive.

If startup fails, use `sudo journalctl -u atlas -n 80`. To roll back an installer-managed update, identify the exact pre-update backup printed by the installer and run the following in a root shell. This restores the pre-update state. The post-update state is moved aside for recovery.

```sh
backup=/opt/atlas-managed/backup-REPLACE_ME
systemctl stop atlas
state_dir=$(realpath /var/lib/atlas)
previous=$(cat "$backup/previous-release")
test -f "$backup/state.tar.gz" && test -x "$previous/.venv/bin/uvicorn" || exit 1
saved_state=$(mktemp -d "$(dirname "$state_dir")/atlas-post-update-XXXXXXXX")
mv "$state_dir" "$saved_state/state"
install -d -m 0700 "$state_dir"
tar -xzf "$backup/state.tar.gz" -C "$state_dir"
install -m 0600 "$backup/atlas.env" /etc/atlas.env
install -m 0644 "$backup/atlas.service" /etc/systemd/system/atlas.service
ln -sfn "$previous" /opt/atlas-managed/current
systemctl daemon-reload
systemctl start atlas
curl -fsS http://127.0.0.1:8000/health
```

### Upgrade to the extensible tools release

1. Build the frontend from the same release as the Python app. Install `requirements.txt` in the controller venv. If enabling MCP, install `requirements-mcp.txt` or pass `--mcp` to the managed installer. If enabling PNG visualization or skill assets, install `requirements-documents.txt`.
2. Use the existing service identity and data paths. Stop Atlas before taking a consistent backup of the state directory and the active release and service configuration. Include SQLite sidecars, the encryption-key companion file, and filesystem-backed attachments. Keep environment and backups private.
3. Deploy the matching `app/`, compiled dashboard and complete `migrations/` directory. Start Atlas and check `/health`. Atlas migrates existing state to schema 57. Check a prior conversation and pending job, and test only the optional integrations you have enabled. Imported capabilities require owner review and scope grants.
4. To roll back, stop the services, preserve the current state separately, then restore the previous release, configuration and its matching pre-upgrade state backup together. A backup restore excludes activity created after the backup. Test rollback on a disposable copy before relying on it in production.

### Upgrade an existing VPS with the SQLite launcher workaround

1. In the source checkout run `git switch atlas-clawui`, `git pull --ff-only origin atlas-clawui`, `npm ci --prefix frontend` and `npm run build --prefix frontend`. Build before stopping the running service. Use the original service's working directory, Python environment, and port in the next steps. Inspect the unit and any overrides with `sudo systemctl cat atlas` in a private terminal.
2. Run `sudo systemctl stop atlas`. Save the deployed app, the active unit and its overrides, and the environment file to a root-only backup directory. Back up the entire Atlas state directory containing the actual `ATLAS_DB_PATH`, its companion `.key`, SQLite sidecars and `workspaces/`. With a dynamic systemd user, use `realpath /var/lib/atlas` to locate its storage. Keep any data under the working directory intact.
3. Deploy the new `app/` (including built `app/dashboard/next/`) and all of `migrations/` using your current layout. Install backend requirements in the service's venv. With that venv, run `python -c 'import asyncio; from app.database.store import check_sqlite; asyncio.run(check_sqlite())'` from the application directory.
4. Replace the temporary `start_atlas.py` command in the active unit or override with `/opt/atlas/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 32`, adjusting the path and port to the existing service. Keep the existing environment, database path and reverse proxy. Run `sudo systemctl daemon-reload` and `sudo systemctl start atlas`. Check `/health`, open the dashboard, and create a test chat run. Schema 16 upgrades existing runs and events in a single transaction. Once confirmed, the temporary launcher and `pysqlite3-binary` can be removed from this deployment.
5. If rollback is needed, stop Atlas and preserve the current state separately. Restore the previous deployed application, unit and **matching pre-upgrade state backup**, then reload systemd and restart the previous release. Older Atlas builds reject schema 16.

Atlas checks for SQLite 3.35+, JSON, FTS5 and writable WAL storage at startup. These are the capabilities of the SQLite library imported by the service’s Python, which can differ from the `sqlite3` command on the machine.

## Files and dependencies

| Location | Responsibility |
| --- | --- |
| app/main.py, app/api/chat.py | FastAPI lifecycle, health, authorization, chat and metadata recording |
| app/config.py, .env.example | Validated settings, endpoints and credential loading |
| app/core/executor.py, app/tools/registry.py | Agent execution, tool schemas, permission checks, dispatch and replay handling |
| app/tools/scoped.py, app/tools/workspace.py, app/api/writes.py | Request-scoped tools, private and project files, and human write approvals |
| app/tools/integrations.py, app/tools/diagnostic_process.py | Search, GitHub metadata, system information and isolated diagnostics |
| app/providers/ | Provider contract, compatible HTTP adapter and priority routing |
| app/api/team.py, app/core/team.py | Team management, roles, sessions, audit and membership |
| app/interfaces/discord_bot.py, requirements-discord.txt | Optional Discord gateway and slash command |
| app/api/memory.py, app/memory/store.py | Scoped note management, selective extraction and indexed retrieval |
| app/database/store.py, migrations/ | Async database lifecycle and ordered schema evolution |
| tests/ | Offline acceptance tests and opt-in live provider checks |
| app/api/jobs.py, app/workers/, requirements-worker.txt, scripts/atlas-worker.service | Persistent queue, interval scheduling, authenticated worker and optional worker deployment |
| scripts/atlas.service | Single-process Ubuntu deployment |
| requirements.txt, requirements-dev.txt | Runtime dependencies and pytest |

FastAPI and Pydantic implement the HTTP contract and input validation. Uvicorn serves ASGI. HTTPX handles async upstream connections, aiosqlite keeps disk access off the event loop, and python-dotenv reads local settings. APScheduler provides the asyncio scheduling timer. Pytest is a development dependency. Telegram and additional model providers remain future integrations.

## Verify the web console

Use Node.js 20.19+ or 22.12+ to build the browser assets, then start FastAPI as usual.

```sh
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python -m pip install playwright
.venv/bin/python scripts/check_chat_browser.py
.venv/bin/python scripts/check_stitch_browser.py --screenshots /tmp/atlas-dashboard
.venv/bin/python -m pytest -q
```

Open `/dashboard/` for the ClawUI-based console. Existing `/dashboard/next/` links still work, and `/dashboard/legacy/` redirects to the current console. The browser checks use Playwright, system Chromium and a disposable installation with mock inference. Keep streaming response buffering disabled for `/v1/runs/*/stream` in the deployment proxy and use HTTPS for remote sign-in. [Frontend attribution](THIRD_PARTY_NOTICES.md)

Use **Search chats** in the sidebar or drawer to find private or project conversations. Use **Next** for older result pages. Bookmark a saved chat or approval review to reopen it with an authorized account. PDF browser verification requires the optional reportlab library.

## Inspect model capabilities

Open **Model Providers → Configure** to load the provider’s live catalog into the **Model** dropdown. OpenRouter offers eligible free IDs and unpinned AI Horde offers chat models with active workers. Fixed routes show their approved model. Providers that require authentication load the catalog after a key is saved. Use **Refresh models** to query again or **Enter model ID** on OpenRouter and unpinned AI Horde to use manual entry. The panel shows published limits and the active Atlas output cap separately. Provider account quotas and Atlas tool permissions still apply.

## Tune model sampling

In **Model Providers → Model sampling**, owners and admins can set temperature (0–2) or top-p (greater than 0, up to 1) for the approved Gemini Flash-Lite and Groq Llama routes. Clear a field and save to use the provider default for that parameter. The setting applies to new chat requests, streams, agent jobs and connection tests on that exact route. Each fallback route uses its own configuration.

Atlas leaves sampling parameters unset for the OpenRouter free router, NVIDIA NIM, Ollama and custom endpoints in this release. Sampling does not change route order, credentials or free-tier eligibility. [Gemini generation settings](https://ai.google.dev/api/generate-content) · [Groq chat completion API](https://console.groq.com/docs/api-reference)

## Inspect and generate documents

With **Tools** enabled and the file read grant, Atlas can list text attachments, search beyond the initial excerpt, and read byte ranges. It can inspect other authorized conversations in the same scope when it has their conversation ID. Results include filename, offsets and a continuation cursor. Tell Atlas the phrase, section or file you want to find. Text and source files use bounded literal scans. Use `index_chat_document` for PDF, DOCX, XLSX, PPTX or a safe ZIP with UTF-8 text members. Indexing preserves the original and reports whether supported text was indexed or processing was partial. Section references identify PDFs by page, Word text by paragraph or table row, spreadsheets by sheet and row, slides by number, and archive text by member name. Tools-enabled chat can recall relevant indexed sections from the same authorized scope.

The generated-file tools can build TXT and Markdown incrementally, copy authorized text ranges without sending the whole source through a model, convert indexed documents to TXT or Markdown with source references, and package completed files as a ZIP. Each reply has a 50 MB default output budget, and the installation has a 500 MB default generated-file quota. Adjust `ATLAS_ARTIFACT_LIMIT_BYTES` and `ATLAS_ARTIFACT_STORAGE_BYTES` when storage permits. Files attach after the completed reply commits. Cancelling the run discards unfinished work.

Install `requirements-documents.txt` in the controller environment for isolated PDF input parsing, PDF/XLSX/PPTX generation and bounded image preparation. PDF indexing extracts text from up to 100 pages and reports image-only pages as partial. It has no OCR. ZIP and Office processing rejects traversal, expansion-limit violations, encrypted archives and XML entities. Original-upload and indexing limits are set with `ATLAS_ATTACHMENT_LIMIT_BYTES`, `ATLAS_ATTACHMENT_STORAGE_BYTES` and `ATLAS_DOCUMENT_TEXT_LIMIT`. Atlas keeps the original upload and may send a smaller JPEG for vision inference. The image path processes one image at a time and rejects images over 16 megapixels. Small, compatible originals are still sent directly.

## Automatic memory and context

In **Workspace → Memory → Memory settings**, enable automatic capture for your account. Atlas looks for explicit, durable statements in completed user turns, including preferences, core facts, project decisions, recent completions and open tasks. Capture runs locally. The frequency setting processes a durable batch every N eligible turns. Disabling capture or changing the cadence discards the unfinished batch. Notes matching a named fact or preference can update in place. Ordinary conversation, temporary statements and recognizable credentials are skipped. Automatic project notes are visible to that project's members.

The Memory list shows the category, source turn, last observation and expiry. Edit or delete a note as before, or pause its recall from the edit dialog. Editing fixes the wording against later automatic replacement. The retention period applies to automatic notes. Default retention is 90 days, and expired notes are skipped for inference and removed in bounded batches. Automatic capture starts disabled. Manual memories retain their existing behavior.

The context budget limits supplemental documents, recalled notes and recent history using a conservative byte-based estimate. Atlas uses a lower documented route limit when available. Named conversations keep a rolling summary of older decisions, constraints, unfinished tasks and recorded tool outcomes. Atlas learns these excerpts from the existing transcript in bounded batches after successful replies. A new deployment builds summaries gradually when older conversations are used. Summaries stay inside their conversation, follow its deletion lifecycle and are independent of automatic memory notes.

Editing or regenerating a message uses only evidence from before that message. Use **Load earlier messages** to see the original transcript. The summary is extractive, so wording and outcomes are captured selectively. Raw tool payloads and exact per-model token counts remain pending.

## Manage agent documents and chat files

Owners can open **Assistant → Agent Documents** to read and edit the installation’s Markdown files. The required files are `IDENTITY.md`, `SOUL.md`, `AGENTS.md`, `TOOLS.md`, `USER.md` and `MEMORY.md`. Identity and soul edit through the installation’s Assistant Settings form. The other four have built-in defaults and can be edited in the library. Required files are protected from deletion. Add a custom Markdown file by typing or loading a UTF-8 file, then choose whether to include it in agent context. The library holds up to eight custom files of 4,000 characters each. Active content applies across the installation and may be sent to inference providers, so keep secrets and private notes out of these documents. Personal and project identity preferences still follow their own inheritance rules.

Choose the paperclip for UTF-8 text and source files, PDF, DOCX, XLSX, PPTX, safe ZIP archives, PNG and JPEG. Each file can be up to **50 MB (50,000,000 bytes)**. Use **Save to chat** to keep the original without sending it to a model. The first attachment in an empty chat creates a named conversation. Each send accepts one attachment, and a conversation can retain up to 16 uploads. Text files above 1 MiB send their first 64 KiB to the model. Image analysis requires a compatible route. Originals up to 1 MiB can be sent directly, and optional image preparation can send a smaller copy of larger uploads. Set any reverse proxy's request body limit to at least 50 MB for uploads, and allow room for the temporary file and SQLite database growth.

To receive a file, enable **Tools** in Chat and ask Atlas to create a specific file, such as “Create a Word document named notes.docx with a summary of this conversation.” A tool-capable route and permission to propose files are required. Atlas attaches up to four finished files to a completed reply; see the configured output budget and optional formats below. Download links remain on the message and use its conversation access rules. Workspace writes use the separate approval flow.

## Configure conversation behavior

Open **Assistant → Assistant Settings**, or choose **Assistant settings** in the chat execution inspector. Select **My private chats**, **Installation defaults** or a project. In **Behavior**, set the assistant name (up to 60 characters), purpose (400 characters), reply style and optional Markdown directives (2,000 characters). **Effective settings** shows each value and where it came from. Clear a text field or select **Inherit style** to restore inheritance.

Personal overrides apply to your private conversations and agent jobs. Project overrides apply to that project's conversations and jobs. Individual fields inherit from installation defaults. Web chat shows the current scoped name. Web chat, Discord, scoped API sessions and new agent jobs use these two documents in their system context whenever they call a provider. The **Download IDENTITY.md** and **Download SOUL.md** links export the current effective documents. Both are generated from the saved Atlas preferences and use the same scope permissions. Editing a downloaded copy on disk does not affect Atlas.

Standalone prompts such as “Who are you?” or “What’s your name?” return the saved assistant name directly in Atlas. Questions about the inference provider, compound requests and chat messages with attachments still use normal inference. A resumed job keeps its saved context. The stateless `POST /v1/chat` API uses the messages supplied by its caller.

The installation owner can set defaults. Writable accounts can configure their private chats. Project members can review shared settings, and the owner or creating administrator can edit them while a member. Treat installation and project directives as visible to everyone in their scope.

Under **Assistant Settings → Tools & limits**, choose a settings scope and select a tool to block it. Each row lists what blocks access for your account. Personal restrictions cover private requests and private agent jobs. Project restrictions cover shared requests and agent jobs in that project. Installation restrictions cover both. Clearing a checkbox removes only that scope’s restriction. A pending file change can still be rejected after file proposals are blocked.

In **Assistant Settings → Tools & limits**, choose a scope and set model turns or tool calls per request or job. A blank field inherits its enclosing policy. Set tool calls to zero for text-only execution. The screen shows the effective chat and job ceilings. Lower limits apply at the next execution check, including when resuming a job.

In **Settings → Model Providers → Configure**, select a model to see its catalog-reported image input, tool calling and streaming capabilities. Providers can omit these fields. The OpenRouter free router can select a different underlying model for each request.

For the optional vision check, set ATLAS_LIVE_IMAGE_MODEL to the specific free OpenRouter vision model you want to qualify, then run .venv/bin/python -m pytest -q tests/test_live.py -k streamed with ATLAS_LIVE_TESTS=1 in the shell. The image check uses a generated color swatch and a disposable database.

**Settings → Model Providers → Provider rate limits** displays the latest observed limit for each enabled route. **Refresh rate limits** refreshes the saved observation and countdown from Atlas. A provider can omit Retry-After. Observations clear on controller restart or when the provider is updated.

In **Settings → Model Providers**, choose **Check OpenRouter quota** to read the account’s daily free-model limit, used and remaining requests. OpenRouter’s day resets at midnight UTC. Exempt usage can follow different rules. This operation requires a saved key and reads OpenRouter metadata without sending an inference request. [OpenRouter rate limits](https://openrouter.ai/docs/api/reference/limits)

## Configure a custom free provider

Approve up to three trusted OpenAI-compatible routes in the controller environment. Each name starts with custom-. Use HTTPS for remote servers or HTTP on literal loopback. The specified model must be free under your gateway configuration.

```dotenv
ATLAS_CUSTOM_FREE_ROUTES='{"custom-lab":{"base_url":"https://gateway.example/v1","model":"local-free-model"}}'
```

Restart the controller, then open **Settings → Model Providers → Configure** for the approved route. Save its dedicated API key and enable the route. Use **Test connection** or select the route in a named conversation. Once enabled, the route is also available to automatic routing and can receive chat and tool context. Use the routing controls to set its order.

Editing the approved endpoint or model requires re-entering a key in the dashboard. **Remove saved provider** disables the route and clears its credential. Remove the saved provider before deleting its approval if you also want to clear the encrypted credential record.

## Configure Ollama

Run Ollama on the controller host and install your intended model. Disable Ollama cloud features with OLLAMA_NO_CLOUD=1 in the Ollama service. Set ATLAS_OLLAMA_MODEL to the installed local model tag and restart Atlas. ATLAS_OLLAMA_BASE_URL defaults to http://127.0.0.1:11434 and accepts literal IPv4 or IPv6 loopback HTTP addresses.

The approved route appears under **Settings → Model Providers**. Discover the installed model, test the connection, and set its order or disable it. You can also select the model in a named conversation. Atlas sends no API key to Ollama. Local model inference consumes its own CPU, RAM and optional GPU resources. Size Ollama for the model separately from the Atlas controller target. [Ollama FAQ](https://docs.ollama.com/faq)

## Configure Gemini

Set ATLAS_GEMINI_FREE_TIER=1 only when using a Gemini API project on the free tier, then restart Atlas. Open **Settings → Model Providers → Gemini** to save its dedicated key and enable gemini-2.5-flash-lite. Reopen **Configure** to check the pinned model metadata and use **Test connection** to send a real request. Atlas cannot determine the Google project billing tier. Use a free-tier project to avoid paid inference. [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)

## Configure Groq

Set ATLAS_GROQ_FREE_PLAN=1 only for an account on Groq’s Free Plan, then restart Atlas. Open **Settings → Model Providers → Groq** to save its dedicated key and enable llama-3.1-8b-instant. The endpoint and model are fixed. This route serves text. Atlas cannot confirm your billing plan. [Groq Free Plan limits](https://console.groq.com/docs/rate-limits)

For PNG and JPEG attachments, **Automatic route** tries known image-capable models first and skips known text-only routes. Unknown capabilities remain eligible for fallback. If a pinned model is known to reject images, Atlas keeps your draft and attachment so you can select another route and send again.


## Configure AI Horde

Open **Model Providers → AI Horde → Configure** as an owner or administrator. The **Model** dropdown automatically lists chat models with active workers. Choose a model and fill **AI Horde API key** during initial setup. The public anonymous key `0000000000` can also be entered. Check **Enabled**, save, and reopen the dialog to use **Test connection**. Leave **Replace API key** blank to keep the saved key when switching models on the official AI Horde endpoint. The route can be selected in chat or moved in the fallback order.

The optional `ATLAS_AI_HORDE_MODEL` setting in `.env.example` pins the model for deployments that prefer an environment-level choice. Leave it blank to choose a model in the dashboard. The key is saved through the dashboard and encrypted in the database. The [public catalog](https://aihorde.net/api/v2/status/models?type=text&chat=true) lists current chat models.

Both the AI Horde configuration dropdown and **Chat → Browse models** list only models with online chat workers. Each entry shows the worker count, number of queued jobs and estimated time to clear that model’s queue. Queue estimates cover the whole model. Individual requests can face different waits or lack an eligible worker. A saved model that goes offline stays in the configuration with an unavailable status.

AI Horde sends chat context to eligible volunteer workers. Atlas requests trusted workers with validated backends and submits chat text and supported tool definitions to the pinned official API. Worker availability, model limits and kudos can affect queueing. The queue and generation deadline is 90 seconds by default and can be configured with `ATLAS_AI_HORDE_TIMEOUT_SECONDS` up to 120 seconds. Atlas attempts to cancel the remote request on Stop or timeout once it knows the request ID. Chat displays a specific message when a queue times out, no worker can serve the request, or a reply is empty or truncated. Use an image-capable route for image attachments.
