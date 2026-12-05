from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class Message(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)
    role: Literal["user", "assistant", "system"]
    content: str = Field(min_length=1, max_length=16000)


class ProviderError(Exception):
    def __init__(self, kind: str, retry_after: float = 0, *, detail: str | None = None):
        super().__init__(kind)
        self.kind = kind
        self.retry_after = retry_after
        self.detail = detail


class FunctionCall(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    arguments: str = Field(max_length=8192)


class ToolCall(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    type: Literal["function"]
    function: FunctionCall


class AssistantTurn(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list, max_length=64)
    truncated: bool = Field(default=False, exclude=True)
    reported_tokens: tuple[int, int] | None = Field(default=None, exclude=True)
    actual_model: str | None = Field(default=None, exclude=True)
    finish_reason: str | None = Field(default=None, exclude=True)
    reasoning_only: bool = Field(default=False, exclude=True)


class Provider(Protocol):
    name: str
    model: str

    async def complete(self, messages: list[dict], tools: list[dict]) -> AssistantTurn: ...
