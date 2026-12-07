"""Gemini API native request and streaming adapter for the approved free model."""
import asyncio
from contextlib import aclosing
import json
from uuid import uuid4

import httpx

from app.config import GEMINI_ROUTE
from app.providers.capabilities import sampling_parameters, thinking_budget
from app.providers.base import AssistantTurn, ProviderError, ToolCall
from app.providers.compatible import failure, retry_delay

MAX_FRAME = 256 * 1024


def native_payload(messages, tools, max_tokens):
    contents = []
    instructions = []
    call_names = {}
    for message in messages:
        role, body = message["role"], message["content"]
        if role == "system":
            instructions.append({"text": body})
            continue
        parts = []
        if role == "tool":
            name = call_names[message["tool_call_id"]]
            parts.append({"functionResponse": {"name": name, "response": {"output": body}}})
        elif isinstance(body, list):
            for item in body:
                if item["type"] == "text":
                    parts.append({"text": item["text"]})
                else:
                    mime, data = item["image_url"]["url"].removeprefix("data:").split(";base64,", 1)
                    parts.append({"inlineData": {"mimeType": mime, "data": data}})
        elif body:
            parts.append({"text": body})
        for call in message.get("tool_calls") or ():
            func = call["function"]
            call_names[call["id"]] = func["name"]
            try:
                args = json.loads(func["arguments"])
            except ValueError:
                args = {}
            parts.append({"functionCall": {"name": func["name"], "args": args if isinstance(args, dict) else {}}})
        wire_role = "model" if role == "assistant" else "user"
        if contents and contents[-1]["role"] == wire_role:
            contents[-1]["parts"].extend(parts)
        else:
            contents.append({"role": wire_role, "parts": parts})
    payload = {"contents": contents, "generationConfig": {
        "maxOutputTokens": max_tokens, "thinkingConfig": {"thinkingBudget": 0},
    }}
    if instructions:
        payload["systemInstruction"] = {"parts": instructions}
    if tools:
        payload["tools"] = [{"functionDeclarations": [
            {"name": func["name"], "description": func.get("description", ""),
             "parametersJsonSchema": func["parameters"]}
            for func in (tool["function"] for tool in tools)
        ]}]
    return payload


async def events(response):
    line = bytearray()
    data_lines = []
    size = 0
    async for chunk in response.aiter_bytes():
        for index, part in enumerate(chunk.split(b"\n")):
            if index:
                field = bytes(line).rstrip(b"\r")
                line.clear()
                if not field and data_lines:
                    yield json.loads(b"\n".join(data_lines))
                    data_lines.clear()
                    size = 0
                elif field.startswith(b"data:"):
                    data_lines.append(field[5:].lstrip())
                    size += len(field) + 1
            line.extend(part)
            if len(line) + size > MAX_FRAME:
                raise ValueError("Gemini frame too large")
    if line.startswith(b"data:"):
        data_lines.append(bytes(line[5:]).lstrip())
    if data_lines:
        yield json.loads(b"\n".join(data_lines))


class GeminiProvider:
    def __init__(self, config, client):
        self.config = config
        self.client = client
        self.name = config.name
        self.model = config.model

    def request(self, method, suffix="", **kwargs):
        if (self.config.base_url, self.model) != GEMINI_ROUTE:
            raise ProviderError("protocol")
        return self.client.stream(method, f"{GEMINI_ROUTE[0]}/models/{self.model}{suffix}",
                                  headers={"x-goog-api-key": self.config.key.get_secret_value()},
                                  follow_redirects=False, timeout=self.config.timeout_seconds, **kwargs)

    @staticmethod
    def check(response):
        if not response.is_success:
            raise failure(response.status_code, retry_delay(response.headers.get("retry-after", "")))

    async def generation_methods(self):
        try:
            async with asyncio.timeout(self.config.timeout_seconds), self.request("GET") as response:
                self.check(response)
                payload = bytearray()
                async for chunk in response.aiter_bytes(8192):
                    payload.extend(chunk)
                    if len(payload) > MAX_FRAME:
                        raise ValueError("Gemini model metadata too large")
            model = json.loads(payload)
            methods = model["supportedGenerationMethods"]
            if model["name"] != "models/" + self.model or not isinstance(methods, list):
                raise ValueError("Incorrect Gemini model metadata")
            return {method for method in methods if isinstance(method, str)}
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout") from None
        except httpx.RequestError:
            raise ProviderError("network") from None
        except (TypeError, ValueError, KeyError):
            raise ProviderError("protocol") from None

    async def stream(self, messages, tools=()):
        calls = []
        finished = False
        truncated = False
        thought = False
        try:
            payload = native_payload(messages, tools, self.config.max_tokens)
            if self.config.decision_schema:
                payload["generationConfig"].update(responseMimeType="application/json",
                                                   responseJsonSchema=self.config.decision_schema)
            budget = thinking_budget(self.config, 24_576)
            if budget is not None:
                payload["generationConfig"]["thinkingConfig"]["thinkingBudget"] = budget if budget >= 512 else 0
            for name, value in sampling_parameters(self.config).items():
                payload["generationConfig"]["topP" if name == "top_p" else name] = value
            async with asyncio.timeout(self.config.timeout_seconds), self.request(
                "POST", ":streamGenerateContent", params={"alt": "sse"}, json=payload,
            ) as response:
                self.check(response)
                async for event in events(response):
                    if event.get("error"):
                        error = event["error"]
                        code = error.get("code")
                        raise failure(code, 0) if type(code) is int else ProviderError("server")
                    if event.get("promptFeedback", {}).get("blockReason"):
                        raise ProviderError("rejected")
                    for candidate in event.get("candidates", []):
                        reason = candidate.get("finishReason")
                        if reason and reason not in {"STOP", "MAX_TOKENS"}:
                            raise ProviderError("rejected" if reason in {"SAFETY", "RECITATION", "BLOCKLIST",
                                                                        "PROHIBITED_CONTENT", "SPII"} else "protocol")
                        finished |= reason in {"STOP", "MAX_TOKENS"}
                        truncated |= reason == "MAX_TOKENS"
                        for part in candidate.get("content", {}).get("parts", []):
                            if part.get("thought"):
                                thought = True
                                continue
                            if "text" in part:
                                if not isinstance(part["text"], str):
                                    raise ValueError("Invalid Gemini text")
                                if part["text"]:
                                    yield part["text"]
                            if "functionCall" in part:
                                function = part["functionCall"]
                                args = function.get("args", {})
                                if not tools or len(calls) >= 10 or not isinstance(args, dict):
                                    raise ValueError("Invalid Gemini tool call")
                                calls.append(ToolCall.model_validate({"id": uuid4().hex, "type": "function", "function": {
                                    "name": function["name"], "arguments": json.dumps(args),
                                }}))
            if not finished:
                raise ProviderError("interrupted")
            if truncated and not self.config.decision_mode:
                raise ProviderError("truncated")
            if calls or self.config.decision_mode:
                yield AssistantTurn(tool_calls=calls, truncated=truncated, reasoning_only=thought,
                                    finish_reason="MAX_TOKENS" if truncated else "STOP")
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout") from None
        except httpx.RequestError:
            raise ProviderError("network") from None
        except (AttributeError, TypeError, ValueError, KeyError):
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
