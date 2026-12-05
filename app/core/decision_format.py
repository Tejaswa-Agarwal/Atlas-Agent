"""Provider-safe decision schemas and strict extraction of a single final object."""
import json
import re

from pydantic import ValidationError

from app.core.cognition import Decision, SECRET
from app.providers.base import ProviderError

ARGUMENTS = {
    "calculate_date": ("start", "days"),
    "delegate": ("subgoal", "criterion"),
    "select_goal": ("topic", "subgoal", "criterion"),
    "read_note": ("note",),
    "write_note": ("note", "draft"),
    "propose_file": ("draft",),
}
EXAMPLES = {
    "calculate_date": {"start": "2026-01-15", "days": 7},
    "delegate": {"subgoal": "Check the available evidence", "criterion": "Identify a supporting observation"},
    "select_goal": {"topic": "an exact approved topic", "subgoal": "Study the approved topic", "criterion": "Record a source"},
    "read_note": {"note": "journal"},
    "write_note": {"note": "research", "draft": {"content": "A finding attributed to the recorded source."}},
    "propose_file": {"draft": {"content": "Draft for the owner's review."}},
}
OUTPUT_FAILURES = {"invalid_json", "invalid_decision", "disallowed_action", "empty", "reasoning_only", "truncated"}
THOUGHT = re.compile(r"<(think|analysis)>.*?</\1>", re.I | re.S)


def contract(actions, topics):
    schema = Decision.model_json_schema()
    fields = schema["properties"]

    def field(name):
        spec = fields[name]
        return {k: v for k, v in spec.get("anyOf", [spec])[0].items() if k not in {"title", "default"}}

    variants = []
    for action in sorted(actions):
        names = ["action", "summary", *ARGUMENTS.get(action, ())]
        properties = {name: field(name) for name in names}
        properties["action"] = {"type": "string", "enum": [action]}
        if "topic" in properties:
            properties["topic"] = {"type": "string", "enum": topics}
        if "draft" in properties:
            properties["draft"] = {"type": "object", "properties": {"content": {"type": "string", "maxLength": 1200}},
                                   "required": ["content"], "additionalProperties": False}
        variants.append({"type": "object", "properties": properties, "required": names, "additionalProperties": False})
    return {"type": "object", "properties": {"decision": {"anyOf": variants}}, "required": ["decision"],
            "additionalProperties": False}


def prompt(actions):
    lines = ["Return one JSON object with action and summary. Copy the exact key structure for the selected action."]
    if set(actions) & {"write_note", "propose_file"}:
        lines.append("For draft, use an object with just content. No filename, title, source fields or URLs.")
    for action in sorted(actions):
        example = {"action": action, "summary": "Brief reason", **EXAMPLES.get(action, {})}
        lines.append(json.dumps(example, separators=(",", ":")))
    return "\n".join(lines)


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON keys")
    return obj


def extract(text):
    if len(text) > 64_000:
        raise ProviderError("invalid_json", detail="Final response exceeds the decision limit.")
    if not text.lstrip().startswith("{"):
        text = THOUGHT.sub("", text)
        if re.search(r"<\/?(?:think|analysis)>", text, re.I) or not text.strip():
            raise ProviderError("reasoning_only")
    decoder = json.JSONDecoder(object_pairs_hook=unique_object)
    # Parse only complete outer objects. An invalid opening object may contain
    # nested dictionaries that must never become decisions.
    start = text.find("{")
    if start < 0:
        raise ProviderError("invalid_json")
    try:
        value, end = decoder.raw_decode(text, start)
    except (ValueError, RecursionError):
        raise ProviderError("invalid_json") from None
    suffix = text[end:].lstrip()
    if "{" in suffix or text[:start].rstrip().endswith("[") or suffix.startswith("]"):
        raise ProviderError("invalid_json", detail="Return exactly one final JSON object.")
    return value


def validate(text, actions, topics):
    data = extract(text)
    if set(data) == {"decision"}:
        data = data["decision"]
    try:
        decision = Decision.model_validate(data)
    except ValidationError as exc:
        issue = exc.errors(include_input=False, include_context=False, include_url=False)[0]
        path = ".".join(part for part in issue["loc"] if part in Decision.model_fields or part == "content")
        action = data.get("action") if isinstance(data, dict) else None
        if issue["type"] == "value_error" and isinstance(action, str) and action in ARGUMENTS:
            required = ", ".join(ARGUMENTS[action])
            detail = f"This action requires valid {required} and accepts only its listed fields."
            draft = data.get("draft")
            if isinstance(draft, dict) and isinstance(draft.get("content"), str) and SECRET.search(draft["content"]):
                detail = "Remove URLs and credential-like text from the draft. Atlas appends recorded source links."
        elif issue["type"] == "extra_forbidden" and issue["loc"][:1] == ("draft",):
            detail = "draft must contain exactly one field named content. Omit additional fields, including filenames and sources."
        else:
            detail = f"{path or 'Decision'}: {issue['type'].replace('_', ' ')}."
        raise ProviderError("invalid_decision", detail=detail) from None
    if decision.action not in actions:
        raise ProviderError("disallowed_action", detail="The action was outside the current authorization.")
    expected = {"action", "summary", *ARGUMENTS.get(decision.action, ())}
    if set(data) != expected:
        raise ProviderError("invalid_decision", detail="Required fields: " + ", ".join(sorted(expected)) + ".")
    if decision.topic is not None and decision.topic not in topics:
        raise ProviderError("invalid_decision", detail="Choose one approved topic verbatim.")
    return decision
