"""The `speak` prompt."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    gathering_lines,
    intentions_section,
    memories_section,
    named,
    person_line,
)
from village.models.content import PromptStyle
from village.models.contexts import SpeakContext

_RULES_FULL = """\
You are in a conversation. Say your next line, in character, in one or two short sentences.
Do not repeat what was already said. You may lie, gossip or keep secrets.
If your line passes on a rumor or tells about a gathering listed below, set mentions_rumor \
or mentions_gathering to its id, otherwise null.
Set end_conversation to true when there is nothing left to say."""

_RULES_SHORT = """\
Say your next line, in character, in one or two short sentences.
Give the id of any listed rumor or gathering you mention."""

_FORMAT = """\
Answer with JSON only:
{"utterance": "...", "emotion": "neutral|happy|angry|afraid|sad|curious|suspicious|amused", \
"mentions_rumor": null, "mentions_gathering": null, "end_conversation": false}"""


def render_speak(context: SpeakContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a speak call."""
    rules = _RULES_FULL if style == "full" else _RULES_SHORT
    system = "\n\n".join(
        [card_section(context.card, context.role, style), rules, _FORMAT]
    )
    user = "\n\n".join(
        [
            f"{clock_line(context.clock)} You are at {named(context.location)}.",
            f"You are talking with {person_line(context.partner)}",
            memories_section(context.memories, context.clock),
            intentions_section(context.intentions),
            *_news(context),
            *_tension(context),
            _transcript(context),
            f"Lines left in this conversation, including yours: {context.turns_left}",
        ]
    )
    return system, user


def _news(context: SpeakContext) -> list[str]:
    """What the speaker could pass on."""
    blocks = []
    if context.rumors:
        lines = [f"- ({rumor.id}) {rumor.text}" for rumor in context.rumors]
        blocks.append("\n".join(["Rumors you know:", *lines]))
    if context.gatherings:
        blocks.append("\n".join(gathering_lines(context.gatherings, context.clock)))
    return blocks


def _tension(context: SpeakContext) -> list[str]:
    if not context.is_confrontation:
        return []
    return [f"This is a tense confrontation, about this: {context.topic}"]


def _transcript(context: SpeakContext) -> str:
    if not context.transcript:
        return "You speak first."
    lines = [f"{line.speaker}: {line.text}" for line in context.transcript]
    return "\n".join(["Conversation so far:", *lines])
