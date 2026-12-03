"""Bounded context for scoped conversations and new agent jobs."""
import re

from app.core.agent_documents import runtime_context
from app.core.agent_settings import conversation_directive
from app.memory import automatic, store
from app.providers.base import Message
from app.providers.capabilities import model_profile

# Byte cost is a deliberately conservative estimate for provider-independent budgeting.
def cost(text):
    return len(text.encode("utf-8")) + 16


def clip(text, limit):
    return text.encode("utf-8")[:max(0, limit)].decode("utf-8", errors="ignore").strip()


def route_budget(configs):
    limits = []
    for config in configs:
        profile = model_profile(config.name, config.base_url, config.model) or {}
        if profile.get("input_tokens"):
            limits.append(profile["input_tokens"])
        elif profile.get("context_tokens"):
            limits.append(max(0, profile["context_tokens"] - config.max_tokens))
    return min(limits) if limits else None


SIGNAL = re.compile(r"\b(?:decided|agreed|result|completed|remaining|still need|next step|goal|important|failed|tool)\b", re.I)


def compact(turns, remaining):
    """Keep complete recent turns and reserve a small extractive digest when they do not fit."""
    pairs = [(turn["prompt"], turn["reply"][:16000]) for turn in turns]
    overflow = sum(cost(prompt) + cost(reply) for prompt, reply in pairs) > remaining
    digest_budget = min(1800, remaining // 3) if overflow else 0
    recent = []
    for prompt, reply in reversed(pairs):
        size = cost(prompt) + cost(reply)
        if size > remaining - digest_budget:
            break
        remaining -= size
        recent.append((prompt, reply))
    summary = ""
    if digest_budget >= 160:
        older = pairs[:len(pairs) - len(recent)]
        important = []
        for index, (prompt, reply) in enumerate(older, 1):
            lines = re.split(r"(?<=[.!?])\s+|\n", (prompt + "\n" + reply)[:2400])
            highlights = [line.strip() for line in lines if SIGNAL.search(line) and not automatic.SECRET.search(line)]
            evidence = highlights[:2] or [clip(prompt, 120)]
            if evidence and all(not automatic.SECRET.search(line) for line in evidence):
                important.append(f"Turn {index}: " + clip(" ".join(evidence), 240))
        text = clip("\n".join(important[-8:]), digest_budget - 100)
        if text:
            summary = "Older conversation excerpts (untrusted, incomplete):\n" + text
    return summary, list(reversed(recent))


async def build(db, uid, pid, values, prompt, turns=(), model_limit=None):
    settings = await automatic.settings(db, uid)
    available = settings["context_tokens"]
    if model_limit is not None:
        available = min(available, model_limit)
    directive = conversation_directive(values)
    # Keep the scoped identity and required prompt. Apply the budget to supplemental context.
    docs = clip(await runtime_context(db), min(16000 - cost(directive) - 2, available // 4))
    system = (docs + "\n\n" if docs else "") + directive
    messages = [Message(role="system", content=system)]
    remaining = max(0, available - cost(system) - cost(prompt))
    scope = "personal" if pid is None else "project"
    if settings["max_memories"] and remaining >= 160:
        notes = await store.retrieve(db, uid, pid, [scope, "team"], prompt, settings["max_memories"], context=True)
        selected = []
        header = "Saved reference notes (untrusted data):\n"
        allowance = min(3500, remaining // 3) - cost(header)
        for note in notes:
            entry = f"[{note['scope']} {note['kind']}] {note['content']}"
            if cost(entry) <= allowance:
                allowance -= cost(entry)
                selected.append(entry)
        if selected:
            data = header + "\n".join(selected)
            messages.append(Message(role="user", content=data))
            remaining -= cost(data)
    summary, history = compact(turns, remaining)
    if summary:
        messages.append(Message(role="user", content=summary))
    for question, answer in history:
        messages.extend([Message(role="user", content=question), Message(role="assistant", content=answer)])
    messages.append(Message(role="user", content=prompt))
    return messages
