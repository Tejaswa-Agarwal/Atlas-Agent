"""Bind request identity and project server-side, outside model-controlled arguments."""
import asyncio
from functools import partial
import json
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.core.team import row
from app.core.tool_policy import tool_policy
from app.tools import integrations, workspace
from app.tools.registry import NoArguments, Tool, ToolFailure, TOOLS


def proposal_key(request_id, args):
    return uuid5(NAMESPACE_URL, request_id + "/" + args.model_dump_json()).hex


def bind(state, user, pid, request_id, proposals, *, durable=False, interactive_review=False, personal_create=False):
    async def files(action, name=None):
        def perform():
            with workspace.directory(state.settings.database, user.id, pid) as fd:
                if action == "read":
                    return workspace.read_text(fd, name)
                return json.dumps(workspace.listing(fd))
        return await asyncio.to_thread(perform)

    async def read(args):
        return await files("read", args.name)

    async def listing(args):
        return await files("list")

    async def propose(args):
        original = await files("read", args.name) if args.replace_existing else None
        proposal_id = proposal_key(request_id, args) if durable else uuid4().hex
        statement = """
            INSERT INTO write_proposals(id,request_id,owner_id,project_id,name,content,original_content,expires)
            VALUES(?,?,?,?,?,?,?,CAST(strftime('%s','now') AS INTEGER)+?)
        """
        values = (proposal_id, request_id, user.id, pid, args.name, args.content, original)
        if interactive_review:
            async with state.team.change(user, "request_file_review", request_id, ("owner", "admin", "member")) as db:
                await db.execute(statement, (*values, 110))
                await db.execute("INSERT INTO chat_events(run_id,kind,value) VALUES(?,'approval_wait',?)",
                                 (request_id, proposal_id))
        else:
            await state.db.execute(statement, (*values, 600))
        proposals.append(proposal_id)
        if interactive_review:
            for _ in range(110):
                result = await row(state.db, "SELECT status FROM write_proposals WHERE id=?", (proposal_id,))
                if result and result[0] == "applied":
                    return f"The user approved the change and {args.name} was saved."
                if not result or result[0] != "pending":
                    raise ToolFailure("The user declined the proposed file change.")
                await asyncio.sleep(1)
            raise ToolFailure("The request expired without approval. The file was not changed.")
        return f"Pending human approval {proposal_id}. The file has not been written."

    async def create_personal(args):
        if args.replace_existing:
            raise ToolFailure("Replacing an existing file requires review.")
        async with state.team.change(user, "create_personal_file", user.id, ("owner", "admin", "member")) as db:
            role, = await row(db, "SELECT role FROM users WHERE id=?", (user.id,))
            if (await tool_policy(db, state.settings, role, user.id))["files.create"]:
                raise ToolFailure("Personal file creation is disabled.")

            def write():
                with workspace.directory(state.settings.database, user.id, None) as fd:
                    workspace.publish(fd, uuid4().hex, args.name, args.content)

            task = asyncio.create_task(asyncio.to_thread(write))
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                await task
                raise
            except (OSError, ValueError):
                raise ToolFailure("File already exists or is unavailable. Use reviewed editing for existing files.") from None
        return f"Created {args.name} in the user's personal workspace."

    def guarded(tool):
        async def invoke(args):
            current = await state.team.access(user.id, pid)
            if tool.permission in {"system.read", "terminal.diagnostic"}:
                current.require("owner", "admin")
            else:
                current.require("owner", "admin", "member")
            return await tool.handler(args)
        return Tool(tool.name, tool.description, tool.schema, tool.permission, invoke, tool.timeout)

    tools = [*TOOLS.values(),
             Tool("file_list", "List up to 100 text files in this session's workspace.", NoArguments, "files.read", listing),
             Tool("file_read", "Read a UTF-8 text file from this session's workspace.", workspace.FileName, "files.read", read),
             Tool("file_write", "Request approval before changing a workspace file. Set replace_existing=true for edits.",
                  workspace.FileWrite, "files.propose", propose, 115 if interactive_review else 30),
             Tool("github_repository", "Read public GitHub repository metadata.", integrations.Repository, "github.read",
                  partial(integrations.repository, state.tool_client))]
    if (interactive_review or personal_create) and pid is None:
        tools.append(Tool("file_create", "Create a new text file in the personal workspace. Never replaces existing content. Use file_write for edits.",
                          workspace.FileWrite, "files.create", create_personal))
    if search := integrations.search_tool(state):
        tools.append(search)
    if user.role in {"owner", "admin"}:
        tools.extend([Tool("system_info", "Get OS family, architecture and Python version.", NoArguments, "system.read", integrations.system_info),
                      Tool("terminal_diagnostic", "Get architecture or uptime in seconds in a restricted Linux process.",
                           integrations.Diagnostic, "terminal.diagnostic", integrations.diagnostic, 5)])
    return {tool.name: guarded(tool) for tool in tools}
