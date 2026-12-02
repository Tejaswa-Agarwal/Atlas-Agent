"""Documented image support for exact routes. Missing entries mean unknown."""
from app.config import DEFAULTS, GEMINI_ROUTE, GROQ_ROUTE

IMAGE_SUPPORT = {
    ("groq", GROQ_ROUTE[1]): False,
    ("gemini", GEMINI_ROUTE[1]): True,
    ("openrouter", DEFAULTS["openrouter"][1]): True,
}

IMAGE_MIME = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg"}


def accepts_images(provider, model):
    return IMAGE_SUPPORT.get((provider, model))
