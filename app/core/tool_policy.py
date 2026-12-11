"""Resolve deny-only agent tool policy without changing server grants."""
from app.config import TOOL_GRANTS


async def tool_policy(db, config, role, uid=None, pid=None):
    async with db.execute("""
        SELECT permission,user_id,project_id FROM tool_restrictions
        WHERE (user_id IS NULL AND project_id IS NULL) OR user_id=? OR project_id=?
    """, (uid if pid is None else None, pid)) as cursor:
        restrictions = await cursor.fetchall()
    reasons = {grant: [] for grant in sorted(TOOL_GRANTS)}
    for grant, sources in reasons.items():
        if grant not in config.tool_permissions:
            sources.append("server")
        if role == "viewer" or (grant in {"system.read", "terminal.diagnostic"} and role not in {"owner", "admin"}):
            sources.append("role")
        if grant == "web.search" and not config.search_url:
            sources.append("search configuration")
        if grant == "web.fetch" and not config.web_fetch_hosts:
            sources.append("webpage deployment configuration")
        if grant in {"mcp.read", "mcp.call"} and not (config.mcp_http_endpoints or config.mcp_local_profiles):
            sources.append("MCP deployment configuration")
        if grant == "custom_http.call" and not (config.custom_http_endpoints or config.custom_http_methods):
            sources.append("custom HTTP deployment configuration")
        if grant == "sandbox.run" and not (config.executable_profiles or config.python_sandbox or config.shell_sandbox):
            sources.append("executable deployment configuration")
    for grant, user, project in restrictions:
        reasons[grant].append("project" if project else "personal" if user else "installation")
    return reasons


async def current_grants(state, user, pid, *, db=None):
    current = await state.team.access(user.id, pid, db=db)
    reasons = await tool_policy(state.db if db is None else db, state.settings, current.role, user.id, pid)
    return {grant for grant, sources in reasons.items() if not sources}
