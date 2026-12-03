"""The `narrate` prompt: what a close look at a thing shows.

Villagers invent things in their talk (a ledger, a sealed sack) and then wait for someone
to say what is inside; none of them dares to, so the story stalls. The narrator decides,
once: the finding becomes true for everyone present, and stays true. It sees the true
facts and earlier findings, never anyone's memories, so that the truth does not follow
the suspicions of the one who looks. What people then say about it is up to them.
"""

from village.models.content import PromptStyle
from village.models.contexts import NarrateContext

_RULES_FULL = """\
You are the narrator of a medieval village story. Someone looks closely at a thing. Say \
in 1 or 2 short sentences, at most 40 words, what they find: concrete and plain (names, \
numbers, marks, contents), never vague, never "nothing clear". It must agree with the true \
facts and with the earlier findings, which are all true, and it may reveal part of a true \
fact. Do not invent people or anything supernatural, and do not judge who is guilty: say \
only what can be seen. Only the villagers and places named in the situation exist: a name \
or a place someone made up in talk stays made up, never write it on a sack, a page or a \
stamp."""

_RULES_SHORT = """\
Narrator: say in 1 or 2 short sentences, at most 40 words, what the close look finds:
concrete and plain, never vague; agree with the true facts and earlier findings; no
people or places but those named, no verdict."""

_FORMAT = """\
Answer with JSON only:
{"finding": "..."}"""


def render_narrate(context: NarrateContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a narrate call."""
    rules = _RULES_FULL if style == "full" else _RULES_SHORT
    company = ", ".join(person.name for person in context.companions)
    lines = [
        f"Situation: {context.situation}" if context.situation else "",
        _listed("True facts:", context.facts),
        _listed("Earlier findings:", context.findings),
        _listed("What was said about it:", context.records),
        f"Day {context.clock.day}, at {context.location.name}. "
        f"{context.examiner.name}{f' with {company}' if company else ''} "
        f"is {context.task}.",
        f"Thing looked at: {context.thing}",
    ]
    return f"{rules}\n\n{_FORMAT}", "\n\n".join(line for line in lines if line)


def _listed(title: str, items: list[str]) -> str:
    return "\n".join([title, *(f"- {item}" for item in items)]) if items else ""
