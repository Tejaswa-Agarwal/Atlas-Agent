"""Documented capabilities for exact provider routes."""
from app.config import AI_HORDE_BASE, DEFAULTS, GEMINI_ROUTE, GROQ_ROUTE, ProviderConfig

IMAGE_SUPPORT = {
    ("groq", GROQ_ROUTE[1]): False,
    ("gemini", GEMINI_ROUTE[1]): True,
    ("openrouter", DEFAULTS["openrouter"][1]): True,
}

IMAGE_MIME = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg"}


def accepts_images(provider, model):
    if provider == "aihorde":
        return False
    return IMAGE_SUPPORT.get((provider, model))


# Limits describe the published model or endpoint, independently of Atlas's output budget.
MODEL_PROFILES = {
    ("gemini", *GEMINI_ROUTE): {
        "input_tokens": 1_048_576, "output_tokens": 65_536,
        "images": True, "tools": True, "streaming": True,
        "source": "https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash-lite",
    },
    ("groq", *GROQ_ROUTE): {
        "context_tokens": 131_072, "output_tokens": 131_072,
        "images": False, "tools": True, "streaming": True,
        "source": "https://console.groq.com/docs/model/llama-3.1-8b-instant",
    },
    ("nvidia", *DEFAULTS["nvidia"]): {
        "context_tokens": 1_048_576, "output_tokens": 32_768, "default_output_tokens": 16_384,
        "images": False, "tools": True, "streaming": True,
        "source": "https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/modelcard",
    },
    ("openrouter", *DEFAULTS["openrouter"]): {
        "dynamic": True, "streaming": True,
        "source": "https://openrouter.ai/openrouter/free",
    },
}


def model_profile(name: str, base_url: str, model: str) -> dict | None:
    if (name, base_url) == ("aihorde", AI_HORDE_BASE):
        return {"output_tokens": 16_384, "images": False, "streaming": False,
                "source": "https://aihorde.net/api/"}
    return MODEL_PROFILES.get((name, base_url, model))


SAMPLING_ROUTES = {
    ("gemini", *GEMINI_ROUTE),
    ("groq", *GROQ_ROUTE),
}


def allows_sampling(config: ProviderConfig) -> bool:
    return (config.name, config.base_url, config.model) in SAMPLING_ROUTES


def sampling_parameters(config: ProviderConfig) -> dict[str, float]:
    if not allows_sampling(config):
        return {}
    return {name: value for name, value in (("temperature", config.temperature), ("top_p", config.top_p))
            if value is not None}


def thinking_budget(config: ProviderConfig, maximum: int) -> int | None:
    """Keep part of the total output allowance available for the final answer."""
    if config.thinking == "provider":
        return None
    if config.thinking == "off":
        return 0
    reserve = min(256, max(1, config.max_tokens // 4))
    return min(config.reasoning_budget or maximum, maximum, config.max_tokens - reserve)


def compatible_reasoning(config: ProviderConfig) -> dict:
    if (config.name, config.base_url, config.model) != ("nvidia", *DEFAULTS["nvidia"]):
        return {}
    budget = thinking_budget(config, 16_384 if config.reasoning_budget is None else 32_768)
    if budget is None:
        return {}
    return {"chat_template_kwargs": {"enable_thinking": bool(budget)},
            **({"reasoning_budget": budget} if budget else {})}
