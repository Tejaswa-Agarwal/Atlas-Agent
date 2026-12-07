"""Ollama's loopback-only native API and newline-delimited chat responses."""
import asyncio
from contextlib import aclosing
import json
from uuid import uuid4

import httpx

from app.providers.base import AssistantTurn, ProviderError, ToolCall
from app.providers.compatible import failure, retry_delay

MAX_FRAME = 256 * 1024


def native_messages(messages):
    results = []
    names = {}
    for message in messages:
        role = message["role"]
        body = message["content"]
        record = {"role": role, "content": body or ""}
        if isinstance(body, list):
            record["content"] = "".join(part["text"] for part in body if part["type"] == "text")
            record["images"] = [part["image_url"]["url"].split(";base64,", 1)[1]
                                for part in body if part["type"] == "image_url"]
        if role == "tool":
            record["tool_name"] = names[message["tool_call_id"]]
        if message.get("tool_calls"):
            calls = []
            for call in message["tool_calls"]:
                function = call["function"]
                names[call["id"]] = function["name"]
                try:
                    args = json.loads(function["arguments"])
                except ValueError:
                    args = {}
                calls.append({"function": {"name": function["name"], "arguments": args}})
            record["tool_calls"] = calls
        results.append(record)
    return results


def check_status(response):
    if not response.is_success:
        raise failure(response.status_code, retry_delay(response.headers.get("retry-after", "")))


async def frames(response):
    pending = bytearray()
    async for data in response.aiter_bytes():
        for index, line in enumerate(data.split(b"\n")):
            if index:
                if pending.strip():
                    yield json.loads(pending)
                pending.clear()
            pending.extend(line)
            if len(pending) > MAX_FRAME:
                raise ValueError("Ollama frame too large")
    if pending.strip():
        yield json.loads(pending)


class OllamaProvider:
    def __init__(self, config, client):
        self.config = config
        self.client = client
        self.name = config.name
        self.model = config.model

    async def models(self):
        try:
            async with asyncio.timeout(self.config.timeout_seconds), self.client.stream(
                "GET", self.config.base_url + "/api/tags", follow_redirects=False,
                timeout=self.config.timeout_seconds,
            ) as response:
                check_status(response)
                payload = bytearray()
                async for data in response.aiter_bytes(8192):
                    payload.extend(data)
                    if len(payload) > MAX_FRAME:
                        raise ValueError("Ollama catalog too large")
            models = json.loads(payload)["models"]
            if not isinstance(models, list):
                raise ValueError("Invalid Ollama catalog")
            return {item["name"] for item in models if isinstance(item, dict)
                    and isinstance(item.get("name"), str)
                    and not (item.get("remote_model") or item.get("remote_host"))}
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout") from None
        except httpx.RequestError:
            raise ProviderError("network") from None
        except (TypeError, ValueError, KeyError):
            raise ProviderError("protocol") from None

    async def stream(self, messages, tools=()):
        truncated = False
        thought = False
        try:
            async with asyncio.timeout(self.config.timeout_seconds):
                if self.model not in await self.models():
                    raise ProviderError("not_found")
                payload = {"model": self.model, "messages": native_messages(messages), "stream": True,
                           "options": {"num_predict": self.config.max_tokens}}
                if self.config.decision_schema:
                    payload["format"] = self.config.decision_schema
                if tools:
                    payload["tools"] = tools
                async with self.client.stream("POST", self.config.base_url + "/api/chat",
                        json=payload, follow_redirects=False, timeout=self.config.timeout_seconds) as response:
                    check_status(response)
                    calls = []
                    async for frame in frames(response):
                        if frame.get("error"):
                            raise ProviderError("server")
                        message = frame.get("message", {})
                        thought |= bool(message.get("thinking"))
                        content = message.get("content", "")
                        if not isinstance(content, str):
                            raise ValueError("Invalid Ollama message")
                        if content:
                            yield content
                        for call in message.get("tool_calls") or ():
                            function = call["function"]
                            if not tools or len(calls) >= 10 or not isinstance(function["arguments"], dict):
                                raise ValueError("Invalid Ollama tool calls")
                            calls.append(ToolCall.model_validate({"id": uuid4().hex, "type": "function", "function": {
                                "name": function["name"], "arguments": json.dumps(function["arguments"]),
                            }}))
                        if frame.get("done") is True:
                            truncated = frame.get("done_reason") == "length"
                            break
                    else:
                        raise ProviderError("interrupted")
            if truncated and not self.config.decision_mode:
                raise ProviderError("truncated")
            if calls or self.config.decision_mode:
                yield AssistantTurn(tool_calls=calls, truncated=truncated, reasoning_only=thought,
                                    finish_reason="length" if truncated else "stop")
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout") from None
        except httpx.RequestError:
            raise ProviderError("network") from None
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            raise ProviderError("protocol") from None

    async def complete(self, messages, tools):
        parts = []
        size = 0
        async with aclosing(self.stream(messages, tools)) as stream:
            async for item in stream:
                if isinstance(item, AssistantTurn):
                    return item.model_copy(update={"content": "".join(parts) or None, "reasoning_only": item.reasoning_only and not parts})
                size += len(item)
                if size > 64000:
                    raise ProviderError("protocol")
                parts.append(item)
        reply = "".join(parts)
        if not reply.strip():
            raise ProviderError("protocol")
        return AssistantTurn(content=reply)
