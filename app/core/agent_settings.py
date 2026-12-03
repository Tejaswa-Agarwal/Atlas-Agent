"""Assistant identity and presentation preferences for scoped inference."""
import json

DEFAULT_NAME = "Atlas"
FIELDS = ("tone", "instructions", "name", "purpose")

TONES = {
    "technical": "Use a precise, technical tone.",
    "concise": "Keep replies concise and direct.",
    "socratic": "Use a Socratic tone and ask focused questions.",
}


async def resolve(db, user_id=None, project_id=None):
    """Resolve each field independently. Shared chats never include private preferences."""
    async with db.execute("""
        SELECT user_id, project_id, tone, instructions, name, purpose FROM agent_settings
        WHERE (user_id IS NULL AND project_id IS NULL) OR user_id=? OR project_id=?
        ORDER BY (user_id IS NOT NULL OR project_id IS NOT NULL)
    """, (user_id if project_id is None else None, project_id)) as cursor:
        rows = await cursor.fetchall()
    scope = "project" if project_id is not None else "personal" if user_id is not None else "installation"
    overrides = dict.fromkeys(FIELDS)
    effective = {key: {"value": None, "source": "builtin"} for key in overrides}
    for uid, pid, *values in rows:
        source = "personal" if uid is not None else "project" if pid is not None else "installation"
        for key, value in zip(FIELDS, values, strict=True):
            if source == scope:
                overrides[key] = value
            if value is not None:
                effective[key] = {"value": value, "source": source}
    return {"overrides": overrides, "effective": effective}


async def conversation_directive(db, uid, pid):
    values = (await resolve(db, uid, pid))["effective"]
    name = values["name"]["value"]
    purpose = values["purpose"]["value"]
    lines = []
    if name or purpose:
        lines.append(f"Your assistant name is {json.dumps(name or DEFAULT_NAME, ensure_ascii=False)}.")
    if purpose:
        lines.append("Assistant purpose: " + purpose)
    lines.extend((TONES.get(values["tone"]["value"]), values["instructions"]["value"]))
    return "\n".join(filter(None, lines))
