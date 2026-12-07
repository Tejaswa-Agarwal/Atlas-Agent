"""Persist custom credentials with their approved routing identity."""
import json

from cryptography.fernet import InvalidToken
from pydantic import SecretStr

from app.config import AI_HORDE_BASE, DEFAULTS, HOSTED_OPT_IN_ROUTES


def seal_custom_key(vault, name, route, key):
    return vault.encrypt(json.dumps([name, *route, key.get_secret_value()]).encode())


def unseal_custom_key(vault, name, route, encrypted):
    if not encrypted:
        return None
    try:
        saved_name, base, model, key = json.loads(vault.decrypt(encrypted))
    except (InvalidToken, ValueError, TypeError):
        return None
    if (saved_name, base, model) == (name, *route) and isinstance(key, str):
        return SecretStr(key)


async def reserved_custom_keys(db, vault, config):
    keys = [key for key in (config.token, config.worker_token, config.discord_token) if key]
    keys.extend(provider.key for provider in config.providers if provider.name in DEFAULTS)
    async with db.execute("""SELECT encrypted_key FROM managed_providers
        WHERE name IN ('nvidia','openrouter') AND encrypted_key IS NOT NULL""") as cursor:
        for encrypted, in await cursor.fetchall():
            keys.append(SecretStr(vault.decrypt(encrypted).decode()))
    async with db.execute("SELECT encrypted_token FROM discord_integration WHERE encrypted_token IS NOT NULL") as cursor:
        for encrypted, in await cursor.fetchall():
            keys.append(SecretStr(vault.decrypt(encrypted).decode()))
    return keys


async def other_custom_keys(db, vault, config, exclude=None):
    keys = []
    async with db.execute("""SELECT name,model,encrypted_key FROM managed_providers
        WHERE name LIKE 'custom-%' OR name IN ('gemini','groq','aihorde')""") as cursor:
        for name, model, encrypted in await cursor.fetchall():
            route = (AI_HORDE_BASE, model) if name == "aihorde" else (
                HOSTED_OPT_IN_ROUTES.get(name) or config.custom_free_routes.get(name))
            if route and name != exclude:
                key = unseal_custom_key(vault, name, route, encrypted)
                if key:
                    keys.append(key)
    return keys
