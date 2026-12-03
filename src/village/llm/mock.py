"""A deterministic fake LLM: runs the whole engine without GPU or API key."""

import random
from typing import Any

from village.llm.client import LLMRequest, LLMResponse
from village.models.contexts import (
    DecideContext,
    InterviewContext,
    NarrateContext,
    ReflectContext,
    SpeakContext,
    SummarizeContext,
)
from village.models.llm_io import (
    DecideOutput,
    IntentionUpdate,
    InterviewOutput,
    NarrateOutput,
    OpinionUpdate,
    PlanItem,
    Proposal,
    ReflectOutput,
    SpeakOutput,
    SummarizeOutput,
)
from village.world.actions import MAX_DURATION, MIN_DURATION

_LINES = [
    "Good day, {partner}. Business is slow, is it not?",
    "I have heard strange things lately, {partner}.",
    "You look tired, {partner}. Trouble sleeping?",
    "Between us, {partner}, not everyone here is honest.",
    "I would rather not speak of it, {partner}.",
]
_TOPICS = ["the weather", "the latest news", "what you said yesterday"]
_TASKS = [
    ("doing the usual chores", "work"),
    ("carving a wooden spoon", "craft"),
    ("watching the clouds", "leisure"),
    ("humming an old song", "expression"),
    ("taking a nap", "rest"),
]
_THINGS = ["the old chest", "the muddy cart", "the notice on the door"]
_EXAMINE = 0.05
_WHISPER = 0.2
_PROPOSE = 0.1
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
    if isinstance(request.context, SummarizeContext):
        return _summarize(request.context)
    if isinstance(request.context, NarrateContext):
        return _narrate(request.context, rng)
    if isinstance(request.context, InterviewContext):
        return _interview(request.context, rng)
    raise TypeError(f"the mock cannot answer {request.task}")


def _decide(context: DecideContext, rng: random.Random) -> str:
    # Choosing the type first keeps types with many templates from dominating.
    kinds = sorted({action.type for action in context.legal_actions})
    kind = rng.choice(kinds)
    action = rng.choice([a for a in context.legal_actions if a.type == kind])
    details: dict[str, Any] = {}
    if kind == "talk_to":
        details["topic"] = rng.choice(_TOPICS)
    # A walk with company names no place yet.
    if kind == "go_to" and action.location is None and action.target is None:
        places = [a.location for a in context.legal_actions if a.location]
        details["location"] = rng.choice(places)
    if kind == "do_task":
        details["task"], details["task_kind"] = rng.choice(_TASKS)
        details["duration"] = rng.randint(MIN_DURATION, MAX_DURATION)
        if rng.random() < _EXAMINE:
            details["examine"] = rng.choice(_THINGS)
    intentions = [None, *[intention.id for intention in context.intentions]]
    details["intention_id"] = rng.choice(intentions)
    return DecideOutput(
        reason=f"I feel like it ({kind}).", action=action.model_copy(update=details)
    ).model_dump_json()


def _speak(context: SpeakContext, rng: random.Random) -> str:
    # Sometimes pass on what a fact-bearing memory says, so that facts spread in mock
    # runs too. The words stay short: retelling whole memories would nest them. They
    # must still speak of the fact, or it is not passed on.
    seeded = [memory for memory in context.memories if memory.seed_ids]
    memory = rng.choice([None, None, *seeded])
    who = context.partner.name if context.partner else "everyone"
    line = rng.choice(_LINES).format(partner=who)
    return SpeakOutput(
        utterance=f"Have you heard? {_gist(memory.content)}" if memory else line,
        emotion=rng.choice(_EMOTIONS),
        whisper=rng.random() < _WHISPER,
        because_memory_ids=[memory.id] if memory else [],
        end_conversation=bool(context.transcript) and rng.random() < 0.3,
        propose=_propose(context, rng),
        come_along=rng.random() < 0.5 if context.proposal else None,
    ).model_dump_json()


def _gist(text: str, words: int = 12) -> str:
    """The first words of a memory, without its quotes."""
    return " ".join(text.replace('"', "").split()[:words])


def _propose(context: SpeakContext, rng: random.Random) -> Proposal | None:
    """Now and then, propose to go somewhere together after the conversation."""
    if context.proposal or context.turns_left < 2 or rng.random() > _PROPOSE:
        return None
    return Proposal(type="go_to", location=rng.choice(context.places).id)


def _summarize(context: SummarizeContext) -> str:
    first = context.lines[0]
    summary = (
        f"{context.initiator.name} and {context.target.name} talked about "
        f"{context.topic}. {first.speaker} said: {first.text}"
    )
    return SummarizeOutput(summary=summary).model_dump_json()


def _narrate(context: NarrateContext, rng: random.Random) -> str:
    mark = rng.choice(["a torn corner", "a fresh stain", "three names in ink"])
    finding = f"On {context.thing} there is {mark}."
    return NarrateOutput(finding=finding).model_dump_json()


def _interview(context: InterviewContext, rng: random.Random) -> str:
    memories = rng.sample(context.memories, min(2, len(context.memories)))
    said = " ".join(memory.content for memory in memories)
    return InterviewOutput(
        answer=f"What I can say is this. {said}" if said else "I could not say.",
        emotion=rng.choice(_EMOTIONS),
        because_memory_ids=[memory.id for memory in memories],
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
