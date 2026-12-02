"""Client for any OpenAI-compatible API (vLLM, DeepSeek, Qwen, ...)."""

import asyncio
import random
import time
from typing import Any

from openai import APIConnectionError, APIStatusError, AsyncOpenAI, OpenAIError

from village.llm.client import LLMRequest, LLMResponse
from village.models.options import JsonMode

TIMEOUT_S = 120
FIRST_DELAY_S = 1.0
MAX_DELAY_S = 60.0
MAX_RETRY_AFTER_S = 300.0
RETRYABLE_STATUS = (408, 409, 429)  # and 5xx
# Wrong key, no credit, forbidden, unknown model: asking again cannot help.
FATAL_STATUS = (401, 402, 403, 404)


class OpenAICompatClient:
    """Sends all requests of a batch concurrently.

    json_mode: "schema" constrains decoding with our JSON Schema (vLLM), "object"
    only asks for JSON (DeepSeek), "none" relies on the prompt alone.
    """

    def __init__(
        self,
        model: str,
        base_url: str | None = None,
        api_key: str | None = None,
        json_mode: JsonMode = "schema",
        extra_body: dict[str, Any] | None = None,
        max_retries: int = 8,
        max_concurrency: int = 32,
    ) -> None:
        self.model = model
        self._json_mode = json_mode
        self._extra_body = extra_body
        self._max_retries = max_retries
        self._slots = asyncio.Semaphore(max_concurrency)
        self._client = AsyncOpenAI(
            base_url=base_url,
            # vLLM needs no key, but the SDK refuses to start without one.
            api_key=api_key or "EMPTY",
            timeout=TIMEOUT_S,
            max_retries=0,  # we do it ourselves, with longer waits
        )

    async def complete(self, requests: list[LLMRequest]) -> list[LLMResponse]:
        """Answer all requests, turning API failures into error responses."""
        return list(await asyncio.gather(*[self._one(request) for request in requests]))

    async def _one(self, request: LLMRequest) -> LLMResponse:
        """One request, with exponential backoff."""
        async with self._slots:
            for retry in range(self._max_retries + 1):
                try:
                    return await self._send(request)
                except OpenAIError as error:
                    failure = error
                if not _is_retryable(failure):
                    return _failed(failure, must_stop=_is_fatal(failure))
                if retry < self._max_retries:
                    await asyncio.sleep(_delay(retry, failure))
        return _failed(failure, must_stop=True)

    async def _send(self, request: LLMRequest) -> LLMResponse:
        start = time.perf_counter()
        reply = await self._client.chat.completions.create(**self._arguments(request))
        usage = reply.usage
        message = reply.choices[0].message if reply.choices else None
        text = (message.content or "") if message else ""
        reasoning = _reasoning_tokens(usage)
        return LLMResponse(
            text=text,
            latency_s=time.perf_counter() - start,
            prompt_tokens=usage.prompt_tokens if usage else None,
            cached_tokens=_cached_tokens(usage),
            completion_tokens=usage.completion_tokens if usage else None,
            thinking=_has_thinking(message, text) or bool(reasoning),
            reasoning_tokens=reasoning,
            cost_usd=_extra(usage, "cost"),
            provider=_extra(reply, "provider"),
            served_model=reply.model,
        )

    def _arguments(self, request: LLMRequest) -> dict[str, Any]:
        arguments: dict[str, Any] = {
            "model": self.model,
            "messages": [message.model_dump() for message in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "seed": request.seed + request.attempt,
        }
        if self._json_mode == "schema":
            arguments["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": request.task,
                    "schema": request.json_schema,
                    "strict": True,
                },
            }
        elif self._json_mode == "object":
            arguments["response_format"] = {"type": "json_object"}
        if self._extra_body:
            arguments["extra_body"] = self._extra_body
        return arguments


def _cached_tokens(usage: Any) -> int | None:
    """Prompt tokens read from the cache. vLLM reports them only when started with
    --enable-prompt-tokens-details."""
    details = getattr(usage, "prompt_tokens_details", None)
    return getattr(details, "cached_tokens", None) if details else None


def _reasoning_tokens(usage: Any) -> int | None:
    details = getattr(usage, "completion_tokens_details", None)
    return getattr(details, "reasoning_tokens", None) if details else None


def _extra(thing: Any, name: str) -> Any:
    """A field the OpenAI SDK does not know, such as OpenRouter's cost or provider."""
    if thing is None:
        return None
    return getattr(thing, name, None) or (
        getattr(thing, "model_extra", None) or {}
    ).get(name)


def _has_thinking(message: Any, text: str) -> bool:
    """A reasoning block, given apart (vLLM's reasoning parser) or left in the text."""
    if message is None:
        return False
    extra = getattr(message, "model_extra", None) or {}
    reasoning = extra.get("reasoning_content") or extra.get("reasoning")
    return bool(reasoning) or "<think>" in text


def _failed(error: OpenAIError, must_stop: bool) -> LLMResponse:
    return LLMResponse(error=f"{type(error).__name__}: {error}", must_stop=must_stop)


def _is_retryable(error: OpenAIError) -> bool:
    if isinstance(error, APIConnectionError):  # timeouts included
        return True
    return (
        isinstance(error, APIStatusError)
        and (error.status_code in RETRYABLE_STATUS or error.status_code >= 500)
        and not _is_out_of_credit(error)
    )


def _is_fatal(error: OpenAIError) -> bool:
    return isinstance(error, APIStatusError) and (
        error.status_code in FATAL_STATUS or _is_out_of_credit(error)
    )


def _is_out_of_credit(error: APIStatusError) -> bool:
    """Some providers say so with the status of a rate limit."""
    return error.code == "insufficient_quota"


def _delay(retry: int, error: OpenAIError) -> float:
    """Seconds to wait: what the server asks for, else 1, 2, 4... with some jitter."""
    if isinstance(error, APIStatusError):
        asked = error.response.headers.get("retry-after", "")
        if asked.isdigit():
            return min(float(asked), MAX_RETRY_AFTER_S)
    return min(FIRST_DELAY_S * 2**retry, MAX_DELAY_S) * random.uniform(0.75, 1.25)
