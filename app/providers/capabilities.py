"""Documented capabilities for exact provider routes."""
from app.config import DEFAULTS, GEMINI_ROUTE, GROQ_ROUTE, ProviderConfig

IMAGE_SUPPORT = {
    ("groq", GROQ_ROUTE[1]): False,
    ("gemini", GEMINI_ROUTE[1]): True,
    ("openrouter", DEFAULTS["openrouter"][1]): True,
}

IMAGE_MIME = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg"}


def accepts_images(provider, model):
    return IMAGE_SUPPORT.get((provider, model))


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
