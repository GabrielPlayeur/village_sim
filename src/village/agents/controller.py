"""The "state -> action" interface. A HumanController can implement it later."""

from dataclasses import dataclass
from typing import Protocol

from village.agents.prompts import render
from village.llm.caller import LLMCaller
from village.llm.client import LLMRequest
from village.models.content import SimSettings
from village.models.contexts import (
    Context,
    DecideContext,
    NarrateContext,
    ReflectContext,
    SpeakContext,
    SummarizeContext,
)
from village.models.llm_io import (
    Action,
    DecideOutput,
    NarrateOutput,
    ReflectOutput,
    SpeakOutput,
    SummarizeOutput,
    output_schema,
)


@dataclass
class Decision:
    """A chosen action and the call it came from."""

    action: Action
    reason: str
    call_id: str
    valid: bool


@dataclass
class Speech:
    """A spoken line and the call it came from."""

    output: SpeakOutput
    call_id: str
    valid: bool


@dataclass
class Reflection:
    """A night's thoughts and the call they came from."""

    output: ReflectOutput
    call_id: str
    valid: bool


@dataclass
class Summary:
    """The record of a conversation and the call it came from."""

    output: SummarizeOutput
    call_id: str
    valid: bool


@dataclass
class Finding:
    """What a close look at a thing showed, and the call it came from."""

    output: NarrateOutput
    call_id: str
    valid: bool


class Controller(Protocol):
    """Chooses for a batch of NPCs at once, so LLM calls can run concurrently."""

    async def decide(
        self, contexts: list[DecideContext], attempt: int = 1, invited: bool = False
    ) -> list[Decision]:
        """One decision per context, in the same order. `attempt` counts the rounds of
        the tick; `invited` marks the answers to an invitation, made in the same round."""
        ...

    async def speak(self, contexts: list[SpeakContext]) -> list[Speech]:
        """One line per context, in the same order."""
        ...

    async def reflect(self, contexts: list[ReflectContext]) -> list[Reflection]:
        """One reflection per context, in the same order."""
        ...

    async def summarize(self, contexts: list[SummarizeContext]) -> list[Summary]:
        """One summary per finished conversation, in the same order."""
        ...

    async def narrate(self, contexts: list[NarrateContext]) -> list[Finding]:
        """One finding per thing examined, in the same order."""
        ...


class LLMController:
    """Controller backed by an LLM."""

    def __init__(self, caller: LLMCaller, settings: SimSettings, seed: int) -> None:
        self._caller = caller
        self._settings = settings
        self._seed = seed

    async def decide(
        self, contexts: list[DecideContext], attempt: int = 1, invited: bool = False
    ) -> list[Decision]:
        """See Controller."""
        again = (f"-{attempt}" if attempt > 1 else "") + ("-invited" if invited else "")
        requests = [
            self._request(
                "decide", ctx, f"decide-{ctx.clock.tick}-{ctx.card.id}{again}"
            )
            for ctx in contexts
        ]
        decisions = []
        for request, result in zip(requests, await self._caller.call(requests)):
            assert isinstance(result.output, DecideOutput)
            action, reason = result.output.action, result.output.reason
            decisions.append(Decision(action, reason, request.call_id, result.valid))
        return decisions

    async def speak(self, contexts: list[SpeakContext]) -> list[Speech]:
        """See Controller."""
        requests = [
            self._request(
                "speak",
                ctx,
                f"speak-{ctx.clock.tick}-{ctx.card.id}-{len(ctx.transcript) + 1}",
            )
            for ctx in contexts
        ]
        speeches = []
        for request, result in zip(requests, await self._caller.call(requests)):
            assert isinstance(result.output, SpeakOutput)
            speeches.append(Speech(result.output, request.call_id, result.valid))
        return speeches

    async def reflect(self, contexts: list[ReflectContext]) -> list[Reflection]:
        """See Controller."""
        requests = [
            self._request("reflect", ctx, f"reflect-{ctx.clock.tick}-{ctx.card.id}")
            for ctx in contexts
        ]
        reflections = []
        for request, result in zip(requests, await self._caller.call(requests)):
            assert isinstance(result.output, ReflectOutput)
            reflections.append(Reflection(result.output, request.call_id, result.valid))
        return reflections

    async def summarize(self, contexts: list[SummarizeContext]) -> list[Summary]:
        """See Controller."""
        requests = [
            self._request(
                "summarize",
                ctx,
                f"summarize-{ctx.conversation_id}",
                npc=ctx.initiator.id,
            )
            for ctx in contexts
        ]
        summaries = []
        for request, result in zip(requests, await self._caller.call(requests)):
            assert isinstance(result.output, SummarizeOutput)
            summaries.append(Summary(result.output, request.call_id, result.valid))
        return summaries

    async def narrate(self, contexts: list[NarrateContext]) -> list[Finding]:
        """See Controller."""
        requests = [
            self._request(
                "narrate",
                ctx,
                f"narrate-{ctx.clock.tick}-{ctx.examiner.id}",
                npc=ctx.examiner.id,
            )
            for ctx in contexts
        ]
        findings = []
        for request, result in zip(requests, await self._caller.call(requests)):
            assert isinstance(result.output, NarrateOutput)
            findings.append(Finding(result.output, request.call_id, result.valid))
        return findings

    def _request(
        self, task: str, context: Context, call_id: str, npc: str | None = None
    ) -> LLMRequest:
        settings = self._settings
        style = settings.prompt_style
        is_reflect = task == "reflect"
        return LLMRequest(
            call_id=call_id,
            task=task,
            npc=npc or context.card.id,  # type: ignore[union-attr]
            tick=context.clock.tick,
            prompt_style=style,
            context=context,
            messages=render(task, context, style),
            json_schema=output_schema(task),
            temperature=settings.temperature,
            max_tokens=settings.reflect_max_tokens
            if is_reflect
            else settings.max_tokens,
            seed=self._seed,
        )
