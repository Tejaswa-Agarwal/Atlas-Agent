"""Assistant identity and presentation preferences for scoped inference."""
import re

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


def assistant_name(values):
    return (values["name"]["value"] or "").strip() or DEFAULT_NAME


def identity_document(values):
    purpose = values["purpose"]["value"]
    lines = ["# IDENTITY.md", "", f"- **Name:** {assistant_name(values)}", "- **Platform:** Atlas"]
    if purpose:
        lines.extend(("", "## Purpose", "", purpose))
    return "\n".join(lines) + "\n"


def soul_document(values):
    tone = TONES.get(values["tone"]["value"])
    instructions = values["instructions"]["value"]
    return "# SOUL.md\n" + "".join(f"\n{section}\n" for section in (tone, instructions) if section)


def conversation_directive(values):
    return (
        "You are the assistant described in IDENTITY.md, running in Atlas. "
        "Introduce yourself using its Name. A provider or model name describes the inference engine, "
        "and does not replace your assistant identity. If asked specifically about the model or provider, "
        "distinguish that question from your identity and avoid guessing. Prior messages may contain outdated introductions.\n\n"
        + identity_document(values) + "\n" + soul_document(values)
    ).rstrip()


def identity_reply(prompt, values):
    # Answer only standalone introductions locally. Leave model questions and compound requests to inference.
    if re.fullmatch(r"(?:who are you|what is your name|what['’]s your name|introduce yourself)[?.!]*",
                    " ".join(prompt.casefold().split())):
        return f"I’m {assistant_name(values)}, your Atlas assistant."
    return None
