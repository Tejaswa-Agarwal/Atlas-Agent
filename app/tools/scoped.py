"""Bind request identity and project server-side, outside model-controlled arguments."""
import asyncio
from functools import partial
import json
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.tools import integrations, workspace
from app.tools.registry import NoArguments, Tool, TOOLS


def proposal_key(request_id, args):
    return uuid5(NAMESPACE_URL, request_id + "/" + args.model_dump_json()).hex


def bind(state, user, pid, request_id, proposals, *, durable=False):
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
        await state.db.execute("""
            INSERT INTO write_proposals(id,request_id,owner_id,project_id,name,content,original_content,expires)
            VALUES(?,?,?,?,?,?,?,CAST(strftime('%s','now') AS INTEGER)+600)
        """, (proposal_id, request_id, user.id, pid, args.name, args.content, original))
        proposals.append(proposal_id)
        return f"Pending human approval {proposal_id}. The file has not been written."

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
             Tool("file_write", "Propose text for a file. To edit an existing file set replace_existing=true. Human approval is required.", workspace.FileWrite, "files.propose", propose),
             Tool("github_repository", "Read public GitHub repository metadata.", integrations.Repository, "github.read",
                  partial(integrations.repository, state.tool_client))]
    if state.settings.search_url:
        tools.append(Tool("web_search", "Return up to five web search results.", integrations.Search, "web.search",
                          partial(integrations.search, state.tool_client, state.settings.search_url)))
    if user.role in {"owner", "admin"}:
        tools.extend([Tool("system_info", "Get OS family, architecture and Python version.", NoArguments, "system.read", integrations.system_info),
                      Tool("terminal_diagnostic", "Get architecture or uptime in seconds in a restricted Linux process.",
                           integrations.Diagnostic, "terminal.diagnostic", integrations.diagnostic, 5)])
    return {tool.name: guarded(tool) for tool in tools}
