"""Run a batch of calls: parse, retry once, fall back, and log everything."""

from dataclasses import dataclass, field

from pydantic import BaseModel

from village.errors import BackendDown
from village.llm.budget import Budget
from village.llm.client import LLMClient, LLMRequest, LLMResponse
from village.llm.parsing import parse_output
from village.models.llm_io import FALLBACKS, OUTPUT_MODELS
from village.models.records import CallRecord
from village.recording.call_log import CallLog

MAX_ATTEMPTS = 2
MAX_DEAD_BATCHES = 3


@dataclass
class CallResult:
    """A usable output. `valid` is False when it is the fallback."""

    output: BaseModel
    valid: bool


@dataclass
class _Pending:
    """Progress of one request through its attempts."""

    request: LLMRequest
    response: LLMResponse = field(default_factory=LLMResponse)
    output: BaseModel | None = None
    errors: list[str] = field(default_factory=list)
    failed_outputs: list[str] = field(default_factory=list)
    latency_s: float = 0.0
    prompt_tokens: int | None = None
    cached_tokens: int | None = None
    completion_tokens: int | None = None
    thinking: bool = False
    reasoning_tokens: int | None = None
    cost_usd: float | None = None


class LLMCaller:
    """Sends requests to the client of their task, or finds them in the log."""

    def __init__(
        self,
        clients: dict[str, LLMClient],
        log: CallLog,
        budget: Budget | None = None,
    ) -> None:
        self._clients = clients
        self._log = log
        self._budget = budget or Budget()
        self._dead_batches = 0

    async def call(self, requests: list[LLMRequest]) -> list[CallResult]:
        """Answer a batch of same-task requests, in order."""
        results = {request.call_id: self._replay(request) for request in requests}
        new = [request for request in requests if results[request.call_id] is None]
        if new:
            self._log.check_all_used_before(new[0].tick)
            self._budget.check()
            for request, result in zip(new, await self._call_backend(new)):
                results[request.call_id] = result
        return [result for result in results.values() if result is not None]

    def _replay(self, request: LLMRequest) -> CallResult | None:
        record = self._log.find(request.call_id, request.messages)
        if record is None:
            return None
        self._budget.add(record)
        output = OUTPUT_MODELS[record.task].model_validate(record.parsed_output)
        return CallResult(output, record.valid)

    async def _call_backend(self, requests: list[LLMRequest]) -> list[CallResult]:
        client = self._clients[requests[0].task]
        batch = [_Pending(request) for request in requests]
        for attempt in range(MAX_ATTEMPTS):
            todo = [item for item in batch if item.output is None]
            if not todo:
                break
            # Retries resend identical messages, so each logged call stays a clean
            # prompt/response pair. Only the attempt number (sampling seed) changes.
            retries = [i.request.model_copy(update={"attempt": attempt}) for i in todo]
            for item, response in zip(todo, await client.complete(retries)):
                _absorb(item, response)
            self._stop_if_told(batch, client.model)
        self._check_alive(batch)
        return [self._finish(item, client.model) for item in batch]

    def _stop_if_told(self, batch: list[_Pending], model: str) -> None:
        """Keep the answers that were paid for, then stop."""
        stopped = [item for item in batch if item.response.must_stop]
        if stopped:
            for item in batch:
                if item.output is not None:
                    self._finish(item, model)
            raise BackendDown(stopped[0].response.error)

    def _check_alive(self, batch: list[_Pending]) -> None:
        dead = all(item.response.error is not None for item in batch)
        # Batches are often a single call, so one dead batch is not proof enough.
        self._dead_batches = self._dead_batches + 1 if dead else 0
        if self._dead_batches >= MAX_DEAD_BATCHES:
            raise BackendDown(
                f"{MAX_DEAD_BATCHES} batches in a row failed: {batch[0].response.error}"
            )

    def _finish(self, item: _Pending, model: str) -> CallResult:
        request = item.request
        valid = item.output is not None
        output = item.output or FALLBACKS[request.task]
        record = CallRecord(
            call_id=request.call_id,
            task=request.task,
            npc=request.npc,
            tick=request.tick,
            prompt_style=request.prompt_style,
            context=request.context.model_dump(mode="json"),
            messages=request.messages,
            raw_output=item.response.text,
            parsed_output=output.model_dump(mode="json", by_alias=True),
            whisper=getattr(output, "whisper", None),
            valid=valid,
            errors=item.errors,
            retry_count=len(item.errors) if valid else len(item.errors) - 1,
            failed_outputs=item.failed_outputs,
            latency_s=round(item.latency_s, 4),
            prompt_tokens=item.prompt_tokens,
            cached_tokens=item.cached_tokens,
            completion_tokens=item.completion_tokens,
            thinking=item.thinking,
            reasoning_tokens=item.reasoning_tokens,
            cost_usd=None if item.cost_usd is None else round(item.cost_usd, 8),
            provider=item.response.provider,
            model=model,
            served_model=item.response.served_model,
            temperature=request.temperature,
        )
        self._log.write(record)
        self._budget.add(record)
        return CallResult(output, valid)


def _absorb(item: _Pending, response: LLMResponse) -> None:
    item.response = response
    item.latency_s += response.latency_s
    # Failed attempts are billed too.
    item.prompt_tokens = _add(item.prompt_tokens, response.prompt_tokens)
    item.cached_tokens = _add(item.cached_tokens, response.cached_tokens)
    item.completion_tokens = _add(item.completion_tokens, response.completion_tokens)
    item.reasoning_tokens = _add(item.reasoning_tokens, response.reasoning_tokens)
    item.thinking = item.thinking or response.thinking
    if response.cost_usd is not None:
        item.cost_usd = (item.cost_usd or 0.0) + response.cost_usd
    if response.error is not None:
        item.errors.append("backend_error")
        return
    item.output, error = parse_output(item.request.task, response.text)
    if error is not None:
        item.errors.append(error)
        item.failed_outputs.append(response.text)


def _add(total: int | None, more: int | None) -> int | None:
    """Sum of token counts, None while the backend said nothing."""
    return total if more is None else (total or 0) + more
