"""Exact-version grants for managed HTTP tools and executable profiles."""
from app.core.team import row

TABLES = {"http":"agent_http_grants", "executable":"agent_executable_grants"}


async def epoch(db, kind, agent_id, name, definition):
    table = TABLES[kind]
    grant = await row(db,f"SELECT epoch FROM {table} WHERE agent_id=? AND name=? AND definition=?",
                      (agent_id,name,definition))
    return grant[0] if grant else None
