"""Resolve the lowest applicable execution ceilings."""

INTERACTIVE = (8, 10)


async def resolve_limits(db, uid, pid, ceiling):
    async with db.execute("""
        SELECT user_id, project_id, turns, calls FROM execution_limits
        WHERE (user_id IS NULL AND project_id IS NULL) OR user_id=? OR project_id=?
        ORDER BY (user_id IS NOT NULL OR project_id IS NOT NULL)
    """, (uid if pid is None else None, pid)) as cursor:
        rows = await cursor.fetchall()
    scope = "project" if pid is not None else "personal" if uid is not None else "installation"
    overrides = {"turns": None, "calls": None}
    effective = {field: {"value": value, "source": "controller"}
                 for field, value in zip(overrides, ceiling, strict=True)}
    for user, project, turns, calls in rows:
        source = "project" if project is not None else "personal" if user is not None else "installation"
        for field, value in (("turns", turns), ("calls", calls)):
            if source == scope:
                overrides[field] = value
            if value is not None and value < effective[field]["value"]:
                effective[field] = {"value": value, "source": source}
    return overrides, effective


async def current_limits(db, uid, pid, ceiling=INTERACTIVE):
    _, limits = await resolve_limits(db, uid, pid, ceiling)
    return limits["turns"]["value"], limits["calls"]["value"]
