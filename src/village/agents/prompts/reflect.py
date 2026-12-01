"""The `reflect` prompt."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    gathering_lines,
    intentions_section,
    named_list,
    person_line,
)
from village.models.content import PromptStyle
from village.models.contexts import ReflectContext

_RULES_FULL = """\
The day is over. Think about it, in character.
- opinions: only people you learned something new about. affinity goes from -5 to 5.
- intentions: at most 3 things you mean to do. To carry on a previous intention, put its \
id in continues. List the ids of the memories that caused each one.
- plan: 3 to 5 slots for tomorrow. Use morning, afternoon or evening. A slot may serve an \
intention: give its id, or new_1, new_2, new_3 for the intentions you list now, by position.
Use the ids in parentheses or brackets."""

_RULES_SHORT = """\
The day is over. Update your opinions (affinity -5 to 5), your intentions (max 3) and plan \
tomorrow (3 to 5 slots). Use the given ids; new_1, new_2, new_3 are your new intentions."""

_FORMAT = """\
Answer with JSON only:
{"opinions": [{"npc": "...", "note": "...", "affinity": 0}], \
"intentions": [{"text": "...", "continues": null, "because_memory_ids": ["..."]}], \
"plan": [{"time_of_day": "morning", "location": "...", "activity": "...", "with": null, \
"intention_id": null}]}"""


def render_reflect(context: ReflectContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a reflect call."""
    rules = _RULES_FULL if style == "full" else _RULES_SHORT
    system = "\n\n".join(
        [card_section(context.card, context.role, style), rules, _FORMAT]
    )
    known = gathering_lines(context.gatherings, context.clock)
    gatherings = ["\n".join(known)] if known else []
    user = "\n\n".join(
        [
            clock_line(context.clock),
            _today(context),
            "\n".join(
                [
                    "Your opinions so far:",
                    *[f"- {person_line(person)}" for person in context.people],
                ]
            ),
            intentions_section(context.intentions),
            *gatherings,
            f"Places: {named_list(context.locations)}",
            "What do you make of it all?",
        ]
    )
    return system, user


def _today(context: ReflectContext) -> str:
    if not context.memories:
        return "Nothing happened today."
    lines = [f"- [{memory.id}] {memory.content}" for memory in context.memories]
    return "\n".join(["What happened today:", *lines])
