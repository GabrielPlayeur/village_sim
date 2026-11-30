"""A deterministic fake LLM: runs the whole engine without GPU or API key."""

import random

from village.llm.client import LLMRequest, LLMResponse
from village.models.contexts import DecideContext, ReflectContext, SpeakContext
from village.models.llm_io import (
    DecideOutput,
    IntentionUpdate,
    OpinionUpdate,
    PlanItem,
    ReflectOutput,
    SpeakOutput,
)
from village.world.actions import MAX_DURATION, MIN_DURATION

_LINES = [
    "Good day, {partner}. Business is slow, is it not?",
    "I have heard strange things lately, {partner}.",
    "You look tired, {partner}. Trouble sleeping?",
    "Between us, {partner}, not everyone here is honest.",
    "I would rather not speak of it, {partner}.",
]
_EMOTIONS = ["neutral", "happy", "curious", "suspicious", "amused"]


class MockLLM:
    """Random but always valid outputs. Each call depends only on (seed, call_id)."""

    model = "mock"

    async def complete(self, requests: list[LLMRequest]) -> list[LLMResponse]:
        """Answer every request."""
        return [LLMResponse(text=_answer(request)) for request in requests]


def _answer(request: LLMRequest) -> str:
    rng = random.Random(f"{request.seed}|{request.call_id}|{request.attempt}")
    if isinstance(request.context, DecideContext):
        return _decide(request.context, rng)
    if isinstance(request.context, SpeakContext):
        return _speak(request.context, rng)
    if isinstance(request.context, ReflectContext):
        return _reflect(request.context, rng)
    raise TypeError(f"the mock cannot answer {request.task}")


def _decide(context: DecideContext, rng: random.Random) -> str:
    # Choosing the type first keeps frequent templates (gifts) from dominating.
    kind = rng.choice(sorted({action.type for action in context.legal_actions}))
    action = rng.choice([a for a in context.legal_actions if a.type == kind])
    if kind in ("work", "rest"):
        duration = rng.randint(MIN_DURATION, MAX_DURATION)
        action = action.model_copy(update={"duration": duration})
    intentions = [None, *[intention.id for intention in context.intentions]]
    action = action.model_copy(update={"intention_id": rng.choice(intentions)})
    return DecideOutput(
        reason=f"I feel like it ({kind}).", action=action
    ).model_dump_json()


def _speak(context: SpeakContext, rng: random.Random) -> str:
    return SpeakOutput(
        utterance=rng.choice(_LINES).format(partner=context.partner.name),
        emotion=rng.choice(_EMOTIONS),
        end_conversation=bool(context.transcript) and rng.random() < 0.3,
    ).model_dump_json()


def _reflect(context: ReflectContext, rng: random.Random) -> str:
    memories = [memory.id for memory in context.memories]
    intentions = [
        IntentionUpdate(
            text=f"Find out more about {rng.choice(context.people).name}",
            because_memory_ids=rng.sample(memories, min(2, len(memories))),
        )
        for _ in range(rng.randint(1, 2))
    ]
    if context.intentions:
        kept = rng.choice(context.intentions)
        intentions.append(
            IntentionUpdate(text=kept.text, continues=kept.id, because_memory_ids=[])
        )
    plan = [
        PlanItem(
            time_of_day=period,
            location=rng.choice(context.locations).id,
            activity="look around",
            with_npc=rng.choice([None, *[person.id for person in context.people]]),
            intention_id=rng.choice([None, "new_1"]),
        )
        for period in ("morning", "afternoon", "evening")
    ]
    opinions = [
        OpinionUpdate(
            npc=person.id,
            note="I am seeing them in a new light.",
            affinity=max(-5, min(5, person.affinity + rng.choice([-1, 1]))),
        )
        for person in rng.sample(context.people, min(2, len(context.people)))
    ]
    output = ReflectOutput(opinions=opinions, intentions=intentions, plan=plan)
    return output.model_dump_json(by_alias=True)
