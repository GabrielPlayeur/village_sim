"""The LLM client interface."""

from typing import Any, Protocol

from pydantic import BaseModel, SerializeAsAny

from village.models.content import PromptStyle
from village.models.llm_io import CallTask
from village.models.records import Message


class LLMRequest(BaseModel):
    """One call to make. `context` is used by the mock and by the call log only."""

    call_id: str
    task: CallTask
    npc: str
    tick: int
    prompt_style: PromptStyle
    context: SerializeAsAny[BaseModel]
    messages: list[Message]
    json_schema: dict[str, Any]
    temperature: float
    max_tokens: int
    seed: int
    attempt: int = 0


class LLMResponse(BaseModel):
    """What the backend returned. `error` is set when the call itself failed.

    `must_stop` means that going on is pointless for now (no network, no credit...).
    """

    text: str = ""
    error: str | None = None
    must_stop: bool = False
    latency_s: float = 0.0
    prompt_tokens: int | None = None  # cached ones included
    cached_tokens: int | None = None  # None: the backend did not say
    completion_tokens: int | None = None  # thinking included
    thinking: bool = False  # the model reasoned before answering
    reasoning_tokens: int | None = None  # part of completion_tokens, if reported
    cost_usd: float | None = None  # what the backend billed (OpenRouter)
    provider: str | None = None  # who served it, behind a router
    served_model: str | None = None  # the exact name the backend reported


class LLMClient(Protocol):
    """Anything that can answer a batch of requests."""

    model: str

    async def complete(self, requests: list[LLMRequest]) -> list[LLMResponse]:
        """Answer all requests concurrently, in order. Must not raise on one failure."""
        ...
