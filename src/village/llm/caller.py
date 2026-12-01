"""Run a batch of calls: parse, retry once, fall back, and log everything."""

from dataclasses import dataclass, field

from pydantic import BaseModel

from village.llm.client import LLMClient, LLMRequest, LLMResponse
from village.llm.parsing import parse_output
from village.models.llm_io import FALLBACKS
from village.models.records import CallRecord
from village.recording.call_log import CallLog

MAX_ATTEMPTS = 2
MAX_DEAD_BATCHES = 3


class BackendDown(RuntimeError):
    """The backend keeps failing: stop instead of filling the dataset with fallbacks."""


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


class LLMCaller:
    """Sends requests to the client of their task."""

    def __init__(self, clients: dict[str, LLMClient], log: CallLog) -> None:
        self._clients = clients
        self._log = log
        self._dead_batches = 0

    async def call(self, requests: list[LLMRequest]) -> list[CallResult]:
        """Answer a batch of same-task requests, in order."""
        if not requests:
            return []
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
        self._check_alive(batch)
        return [self._finish(item, client.model) for item in batch]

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
        self._log.write(
            CallRecord(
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
                prompt_tokens=item.response.prompt_tokens,
                completion_tokens=item.response.completion_tokens,
                model=model,
                temperature=request.temperature,
            )
        )
        return CallResult(output, valid)


def _absorb(item: _Pending, response: LLMResponse) -> None:
    item.response = response
    item.latency_s += response.latency_s
    if response.error is not None:
        item.errors.append("backend_error")
        return
    item.output, error = parse_output(item.request.task, response.text)
    if error is not None:
        item.errors.append(error)
        item.failed_outputs.append(response.text)
