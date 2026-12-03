"""The `speak` prompt."""

from village.agents.prompts.sections import (
    card_section,
    clock_line,
    intentions_section,
    memories_section,
    named,
    opinions_section,
    person_line,
    situation_section,
    system_prompt,
)
from village.models.content import PromptStyle
from village.models.contexts import SpeakContext

_RULES_FULL = """\
You are in a conversation. Say your next line, in character, in one or two short sentences.
Do not repeat what was already said. You may lie, gossip or keep secrets.
Everybody here hears what you say aloud. Set whisper to true if only the person you talk to \
should hear it: the others will see that you whisper.
List in because_memory_ids the memories your line passes on, by their ids in brackets.
Set end_conversation to true once the conversation has done its job: you have said what \
you came to say, or you are going round in circles.
To do something together right after this conversation, set propose (not on the last \
line): {"type": "go_to", "location": "<place id>"} or {"type": "do_task", "task": "...", \
"task_kind": "...", "duration": 1-8}; the other one answers. If the other one has just \
proposed something, set come_along to true only if you go or do it together with them (the \
conversation then ends); if you let them go alone, or refuse, false. Otherwise leave propose and \
come_along null."""

_RULES_SHORT = """\
Say your next line, in character, in one or two short sentences. Only the listener hears a
whisper. Give the ids of the memories your line passes on. End the conversation once it has
done its job. propose: something to do together right after (go_to or do_task); come_along:
true only if you go or do it with them."""

_FORMAT = """\
Answer with JSON only:
{"utterance": "...", "emotion": "neutral|happy|angry|afraid|sad|curious|suspicious|amused", \
"whisper": false, "because_memory_ids": [], "end_conversation": false, "propose": null, \
"come_along": null}"""


def render_speak(context: SpeakContext, style: PromptStyle) -> tuple[str, str]:
    """System and user text of a speak call."""
    system = system_prompt(
        _RULES_FULL if style == "full" else _RULES_SHORT,
        _FORMAT,
        situation_section(context.situation),
        card_section(context.card, context.role, style),
    )
    places = ", ".join(named(place) for place in context.places)
    shared = [
        intentions_section(context.intentions),
        *opinions_section("What you think of others:", context.others),
        memories_section(context.memories, context.clock, with_ids=True),
        (
            f"{clock_line(context.clock)} You are at {named(context.location)}. "
            f"Other places: {places}."
        ),
    ]
    if context.partner is None:
        return system, "\n\n".join([*shared, *_to_everyone(context)])
    talk = [
        f"You are talking with {person_line(context.partner, with_id=False)}",
        f"Also here: {', '.join(b.name for b in context.bystanders) or 'nobody'}",
        *_topic(context),
        _transcript(context),
        *([context.proposal] if context.proposal else []),
        f"Lines left in this conversation, including yours: {context.turns_left}",
    ]
    return system, "\n\n".join([*shared, *talk])


def _to_everyone(context: SpeakContext) -> list[str]:
    """One line said aloud to all who are here: nobody answers in this hour."""
    hearers = ", ".join(person.name for person in context.audience)
    said = [f"{line.speaker}: {line.text}" for line in context.transcript]
    return [
        f"You speak aloud to everyone here: {hearers}.",
        *_topic(context),
        *(["Just said aloud here, before you:\n" + "\n".join(said)] if said else []),
        "Say it in one or two sentences. Everybody hears it: whisper, "
        "end_conversation, propose and come_along do not apply. They may answer you "
        "afterwards.",
    ]


def _topic(context: SpeakContext) -> list[str]:
    return [f"You came to talk about: {context.topic}"] if context.topic else []


def _transcript(context: SpeakContext) -> str:
    if not context.transcript:
        return "You speak first."
    lines = [f"{line.speaker}: {line.text}" for line in context.transcript]
    return "\n".join(["Conversation so far:", *lines])
