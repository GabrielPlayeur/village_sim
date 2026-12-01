"""The `interview` prompt: one question, asked outside of the simulation."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    intentions_section,
    person_line,
    situation_section,
)
from village.models.content import PromptStyle
from village.models.contexts import InterviewContext

_RULES_FULL = """\
Somebody asks you a question, in private. Nobody in the village will hear your answer, so \
speak freely.
Stay in character: answer as you see things, from what you lived and what you were told.
Do not invent events or people. If you do not know, say so.
List in because_memory_ids the memories your answer comes from, by their ids in brackets. \
Leave it empty if there are none."""

_RULES_SHORT = """\
Answer a private question, in character, only from what you know. Give the ids of the memories \
behind your answer."""

_FORMAT = """\
Answer with JSON only:
{"answer": "<1 to 4 sentences>", \
"emotion": "neutral|happy|angry|afraid|sad|curious|suspicious|amused", \
"because_memory_ids": ["..."]}"""


def render_interview(context: InterviewContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of an interview call."""
    system = "\n\n".join(
        [
            card_section(context.card, context.role, style),
            *situation_section(context.situation),
            _RULES_FULL if style == "full" else _RULES_SHORT,
            _FORMAT,
        ]
    )
    people = [f"- {person_line(person)}" for person in context.people]
    user = "\n\n".join(
        [
            clock_line(context.clock),
            "\n".join(["What you think of the others:", *people]),
            _memories(context),
            intentions_section(context.intentions),
            *_plan(context),
            f"The question: {context.question}",
        ]
    )
    return system, user


def _memories(context: InterviewContext) -> str:
    if not context.memories:
        return "You remember nothing special."
    lines = [f"- [{memory.id}] {memory.content}" for memory in context.memories]
    return "\n".join(["What you remember:", *lines])


def _plan(context: InterviewContext) -> list[str]:
    if not context.plan:
        return []
    lines = [
        f"- day {slot.day}, {slot.time_of_day}: {slot.activity}"
        f"{f' with {slot.with_npc}' if slot.with_npc else ''}, at {slot.location}"
        for slot in context.plan
    ]
    return ["\n".join(["Your plan:", *lines])]
