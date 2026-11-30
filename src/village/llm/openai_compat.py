"""Client for any OpenAI-compatible API (vLLM, DeepSeek, Qwen, ...)."""

import asyncio
import time
from typing import Any, Literal

from openai import AsyncOpenAI, OpenAIError

from village.llm.client import LLMRequest, LLMResponse

JsonMode = Literal["schema", "object", "none"]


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
        max_concurrency: int = 32,
    ) -> None:
        self.model = model
        self._json_mode = json_mode
        self._extra_body = extra_body
        self._slots = asyncio.Semaphore(max_concurrency)
        # vLLM needs no key, but the SDK refuses to start without one.
        self._client = AsyncOpenAI(base_url=base_url, api_key=api_key or "EMPTY")

    async def complete(self, requests: list[LLMRequest]) -> list[LLMResponse]:
        """Answer all requests, turning API failures into error responses."""
        return list(await asyncio.gather(*[self._one(request) for request in requests]))

    async def _one(self, request: LLMRequest) -> LLMResponse:
        async with self._slots:
            start = time.perf_counter()
            try:
                reply = await self._client.chat.completions.create(
                    **self._arguments(request)
                )
            except OpenAIError as error:
                latency = time.perf_counter() - start
                return LLMResponse(
                    error=f"{type(error).__name__}: {error}", latency_s=latency
                )
        usage = reply.usage
        return LLMResponse(
            text=(reply.choices[0].message.content or "") if reply.choices else "",
            latency_s=time.perf_counter() - start,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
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
