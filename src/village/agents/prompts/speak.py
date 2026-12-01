"""The `speak` prompt."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    intentions_section,
    memories_section,
    named,
    named_list,
    opinions_section,
    person_line,
    situation_section,
)
from village.models.content import PromptStyle
from village.models.contexts import SpeakContext

_RULES_FULL = """\
You are in a conversation. Say your next line, in character, in one or two short sentences.
Do not repeat what was already said. You may lie, gossip or keep secrets.
Everybody here hears what you say aloud. Set whisper to true if only the person you talk to \
should hear it: the others will see that you whisper.
If your line passes on a rumor listed below, set mentions_rumor to its id, otherwise null.
Set end_conversation to true when there is nothing left to say."""

_RULES_SHORT = """\
Say your next line, in character, in one or two short sentences. Only the listener hears a
whisper. Give the id of any listed rumor you mention."""

_FORMAT = """\
Answer with JSON only:
{"utterance": "...", "emotion": "neutral|happy|angry|afraid|sad|curious|suspicious|amused", \
"whisper": false, "mentions_rumor": null, "end_conversation": false}"""


def render_speak(context: SpeakContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a speak call."""
    rules = _RULES_FULL if style == "full" else _RULES_SHORT
    card = card_section(context.card, context.role, style)
    system = "\n\n".join([card, *situation_section(context.situation), rules, _FORMAT])
    user = "\n\n".join(
        [
            f"{clock_line(context.clock)} You are at {named(context.location)}.",
            f"You are talking with {person_line(context.partner)}",
            f"Also here: {named_list(context.bystanders)}",
            *opinions_section("What you think of others:", context.others),
            memories_section(context.memories, context.clock),
            intentions_section(context.intentions),
            *_rumors(context),
            *_topic(context),
            _transcript(context),
            f"Lines left in this conversation, including yours: {context.turns_left}",
        ]
    )
    return system, user


def _rumors(context: SpeakContext) -> list[str]:
    """What the speaker could pass on."""
    if not context.rumors:
        return []
    lines = [f"- ({rumor.id}) {rumor.text}" for rumor in context.rumors]
    return ["\n".join(["Rumors you know:", *lines])]


def _topic(context: SpeakContext) -> list[str]:
    return [f"You came to talk about: {context.topic}"] if context.topic else []


def _transcript(context: SpeakContext) -> str:
    if not context.transcript:
        return "You speak first."
    lines = [f"{line.speaker}: {line.text}" for line in context.transcript]
    return "\n".join(["Conversation so far:", *lines])
