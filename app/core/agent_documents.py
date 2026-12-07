"""Installation-level Markdown context managed by the owner."""
from pathlib import Path

from app.core.agent_settings import identity_document, resolve, soul_document

STRUCTURED = {"IDENTITY.md": identity_document, "SOUL.md": soul_document}
DEFAULT_DIRECTORY = Path(__file__).resolve().parents[1] / "agent_defaults"
DEFAULTS = {name: (DEFAULT_DIRECTORY / name).read_text(encoding="utf-8")
            for name in ("AGENTS.md", "TOOLS.md", "USER.md", "MEMORY.md")}
REQUIRED = {*STRUCTURED, *DEFAULTS}


async def documents(db):
    async with db.execute("SELECT name,content,active FROM agent_documents ORDER BY name") as cursor:
        return {name: (content, bool(active)) for name, content, active in await cursor.fetchall()}


async def runtime_context(db):
    saved = await documents(db)
    parts = [saved.get(name, (content, True))[0] for name, content in DEFAULTS.items()]
    parts.extend(f"## {name}\n\n{content}" for name, (content, active) in saved.items()
                 if active and name not in REQUIRED)
    return "\n\n".join(part.strip() for part in parts if part.strip())


async def content_for(db, name, saved):
    if name in STRUCTURED:
        return STRUCTURED[name]((await resolve(db))["effective"])
    return saved[name][0] if name in saved else DEFAULTS.get(name)
