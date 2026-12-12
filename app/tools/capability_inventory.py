"""Read-only owner projection of the capability paths used by ordinary chat."""
import json

from app.core.tool_policy import tool_policy
from app.tools import custom_http, job_documents, local_execution, mcp, skills, web_fetch
from app.tools.document_sections import bind_documents
from app.tools.registry import ToolFailure
from app.tools.scoped import bind


def entry(name, source, permissions, policy, *, approval="automatic", risk="read-only",
          status="configured", blockers=(), schema=None, last=None, diagnostic=None):
    return {"name":name,"source":source,"permissions":permissions,
            "approval":approval,"risk":risk,"status":status,
            "restrictions":sorted({reason for permission in permissions for reason in policy.get(permission,())}
                                  | set(blockers)),
            "schema":schema,"last":last,"diagnostic":diagnostic}


async def records(db, sql, params=()):
    async with db.execute(sql,params) as cursor:
        keys = [field[0] for field in cursor.description]
        return [dict(zip(keys,item)) async for item in cursor]


async def last_activity(db, table, key, subject):
    values = await records(db,f"""SELECT outcome,duration_ms,created_at FROM {table}
        WHERE {key}=? ORDER BY id DESC LIMIT 1""",(subject,))
    return values[0] if values else None


async def inventory(state, user, project):
    db = state.db
    policy = await tool_policy(db,state.settings,user.role,user.id,project)
    builtin = bind(state,user,project,"inventory",[],interactive_review=True)
    if page := web_fetch.tool(state,user,project):
        builtin[page.name] = page
    builtin.update(bind_documents(state,user,project,"inventory",None))
    chat_files = job_documents.tools(state,{"id":"inventory"},user,None)
    builtin.update(chat_files)
    result = []
    for name,tool in builtin.items():
        writes = tool.permission in {"files.propose","files.create"}
        approval = "always ask" if name=="file_write" else "automatic"
        risk = "workspace modification" if writes else "restricted diagnostic" if tool.permission.startswith("terminal.") else "read-only"
        if name in chat_files:
            risk = "chat artifact"
        result.append(entry(name,"Built-in",[tool.permission],policy,approval=approval,risk=risk,
                            schema=tool.definition()["function"]["parameters"]))

    scope = ("project",project) if project else ("personal",user.id)
    mcp_grants = {(item["id"],item["tool_name"]):item for item in await mcp.scoped(db,user.id,project)}
    for server in await records(db,"SELECT * FROM mcp_servers ORDER BY id"):
        configured = mcp.configured(state.settings,server)
        available = mcp.transport.available()
        last = await last_activity(db,"mcp_activity","server_id",server["id"])
        status = "disabled" if not server["enabled"] else "unavailable" if not configured or not available else (
            "error" if server["last_error"] else "checked" if server["checked_at"] else "not checked")
        for item in mcp.catalog(server)["tools"]:
            grant = mcp_grants.get((server["id"],item["name"]))
            mode = (grant or {}).get("mode","read" if item["read_only"] else "review")
            if item["input_schema"] is None:
                blockers = ["unsupported schema"]
            elif not grant:
                blockers = ["no matching user or project grant"]
            else:
                blockers = []
            approval = "automatic" if mode=="read" else "always ask"
            if mode=="review" and (grant or {}).get("allow_reuse"):
                approval = "exact 24-hour reuse available"
            result.append(entry(item["name"],"MCP · "+server["id"],[mcp.GRANTS[mode]],policy,approval=approval,
                                risk="read-only" if mode=="read" else "reviewed external operation",
                                status=status,blockers=blockers,schema=item["input_schema"],
                                last=last,diagnostic=server["last_error"]))
        if not mcp.catalog(server)["tools"]:
            result.append(entry(server["id"],"MCP server",[],policy,approval="discovery only",status=status,
                                last=last,diagnostic=server["last_error"]))

    http_grants = {item["id"] for item in await records(db,custom_http.SELECTION,scope)}
    for tool in await records(db,"SELECT id,method,target,enabled,input_schema FROM custom_http_tools ORDER BY id"):
        read = tool["method"]=="GET"
        status = "disabled" if not tool["enabled"] else "configured" if custom_http.permitted(state.settings,tool) else "unavailable"
        result.append(entry(tool["id"],"Custom HTTP",[custom_http.PERMISSION],policy,
                            approval="automatic" if read else "always ask",risk="read-only" if read else "external modification",
                            status=status,blockers=[] if tool["id"] in http_grants else ["no matching user or project grant"],
                            schema=json.loads(tool["input_schema"]),
                            last=await last_activity(db,"custom_http_activity","tool_id",tool["id"])))

    skill_grants = {item["skill_id"] for item in await records(db,"SELECT skill_id FROM skill_grants WHERE scope=? AND subject=?",scope)}
    for item in await skills.list_all(db):
        result.append(entry(item["id"],"Skill",["skills.read",*item["permissions"]],policy,
                            status="configured" if item["enabled"] else "disabled",
                            blockers=[] if item["builtin"] or item["id"] in skill_grants else ["no matching user or project grant"]))

    executable_grants = {item["profile"]:item["version"] for item in await records(db,local_execution.SELECTION,scope)}
    for name in sorted(local_execution.profile_names(state.settings)):
        reviewed = name in local_execution.SOURCE_PROFILES
        diagnostic = None
        blockers = []
        try:
            selected = local_execution.profile(state.settings,name)
            if executable_grants.get(name)!=selected.version:
                blockers.append("no grant for this profile version")
        except ToolFailure as exc:
            diagnostic = str(exc)
        if reviewed and project:
            blockers.append("requires personal background chat")
        result.append(entry(name,"Sandbox",[local_execution.PERMISSION],policy,
                            approval="always ask" if reviewed else "automatic",risk="isolated execution",
                            status="unavailable" if diagnostic else "requires isolation probe",
                            diagnostic=diagnostic,blockers=blockers))
    return result
