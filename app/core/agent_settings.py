"""Presentation preferences for scoped conversation requests."""
TONES = {
    "technical": "Use a precise, technical tone.",
    "concise": "Keep replies concise and direct.",
    "socratic": "Use a Socratic tone and ask focused questions.",
}


async def resolve(db, user_id=None, project_id=None):
    """Resolve each field independently. Shared chats never include private preferences."""
    async with db.execute("""
        SELECT user_id, project_id, tone, instructions FROM agent_settings
        WHERE (user_id IS NULL AND project_id IS NULL) OR user_id=? OR project_id=?
        ORDER BY (user_id IS NOT NULL OR project_id IS NOT NULL)
    """, (user_id if project_id is None else None, project_id)) as cursor:
        rows = await cursor.fetchall()
    scope = "project" if project_id is not None else "personal" if user_id is not None else "installation"
    overrides = {"tone": None, "instructions": None}
    effective = {key: {"value": None, "source": "builtin"} for key in overrides}
    for uid, pid, tone, instructions in rows:
        source = "personal" if uid is not None else "project" if pid is not None else "installation"
        for key, value in (("tone", tone), ("instructions", instructions)):
            if source == scope:
                overrides[key] = value
            if value is not None:
                effective[key] = {"value": value, "source": source}
    return {"overrides": overrides, "effective": effective}


async def conversation_directive(db, uid, pid):
    values = (await resolve(db, uid, pid))["effective"]
    return "\n".join(filter(None, (TONES.get(values["tone"]["value"]), values["instructions"]["value"])))
