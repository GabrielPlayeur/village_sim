"""Text blocks shared by several prompts.

Every prompt is ordered for prefix caching (vLLM, and most APIs): first what is the same
for every call of a task (rules, answer format), then what is the same for every NPC of a
run (places, situation), then the NPC's card, then what changes from call to call, from
the slowest to the fastest (opinions and intentions, memories, the present moment).
"""

from village.models.activity import DaySoFar
from village.models.content import PromptStyle
from village.models.contexts import ClockView, Named, PersonView
from village.models.memory import MemoryEntry
from village.models.social import Intention
from village.models.village import Character, Role


def system_prompt(*parts: str | list[str]) -> str:
    """Join the non-empty parts of a system prompt."""
    flat = [p for part in parts for p in ([part] if isinstance(part, str) else part)]
    return "\n\n".join(p for p in flat if p)


def card_section(card: Character, role: Role, style: PromptStyle) -> str:
    """Who the NPC is. The short style keeps one line."""
    traits = ", ".join(card.traits)
    secret = f"Your secret: {card.secret}" if card.secret else ""
    if style == "short":
        return " ".join(
            filter(
                None,
                [
                    f"You are {card.name}, {card.age}, {role.name}. {traits}.",
                    f"Goal: {card.goals[0]}.",
                    secret,
                ],
            )
        )
    lines = [
        f"You are {card.name}, {card.age}, {role.name} in a small medieval village. "
        f"{role.description}",
        f"Your story: {card.backstory}",
        f"Your usual day: {card.routine}" if card.routine else "",
        f"Personality: {traits}."
        + (f" How you speak: {card.speech_style}" if card.speech_style else ""),
        f"Your goals: {'; '.join(card.goals)}.",
        secret,
        f"What you cannot know: {card.knowledge_limits}",
    ]
    return "\n".join(line for line in lines if line)


def situation_section(situation: str) -> str:
    """What everybody in the village knows, if the event says anything."""
    return f"What everybody knows: {situation}" if situation else ""


def places_section(places: list[Named], center: Named | None = None) -> str:
    """The map, the same for everybody in a run."""
    line = f"Places: {named_list(places)}."
    return f"{line} Every path goes through {named(center)}." if center else line


def clock_line(clock: ClockView) -> str:
    """The date and time."""
    if clock.hour is None:
        return f"It is day {clock.day}, {clock.time_of_day}."
    return f"It is day {clock.day}, {clock.hour}:00 ({clock.time_of_day})."


def day_line(today: DaySoFar) -> str:
    """What the NPC did since the morning: facts, without any advice.

    "Your day so far: 2h of work. You talked with Hilda (the theft at 9:00, the cart at
    11:00) and Tom (the cart at 10:00)."
    """
    hours = [
        f"{today.hours[kind]}h of {kind}"
        for kind in ("work", "craft", "leisure", "expression", "rest")
        if today.hours.get(kind)
    ]
    text = f"Your day so far: {', '.join(hours) or 'no task yet'}."
    by_person: dict[str, list[str]] = {}
    for talk in today.talks:
        by_person.setdefault(talk.with_name, []).append(
            f"{talk.topic} at {talk.hour}:00"
        )
    if by_person:
        people = [f"{name} ({', '.join(talks)})" for name, talks in by_person.items()]
        listed = (
            people[0]
            if len(people) == 1
            else f"{', '.join(people[:-1])} and {people[-1]}"
        )
        text += f" You talked with {listed}."
    return text


def named(thing: Named) -> str:
    """Display name with the id the model must use in its answer."""
    return f"{thing.name} ({thing.id})"


def named_list(things: list[Named]) -> str:
    """Comma-separated names, or 'none'."""
    return ", ".join(named(thing) for thing in things) or "none"


def person_line(person: PersonView, with_id: bool = True) -> str:
    """One other NPC, with the speaker's opinion of them, and what they are doing."""
    who = named(person) if with_id else person.name
    line = f"{who}, {person.role}: affinity {person.affinity:+d}. {person.note}"
    if person.doing:
        line += f" Now: {person.doing}."
    if person.last_seen:
        line += f" Last seen {person.last_seen}."
    return line


def people_section(people: list[PersonView]) -> str:
    """Everyone present."""
    if not people:
        return "Nobody else is here."
    return "\n".join(["People here:", *[f"- {person_line(p)}" for p in people]])


def opinions_section(
    title: str, people: list[PersonView], with_id: bool = False
) -> list[str]:
    """Opinions of people the answer does not need to point at, so without ids."""
    if not people:
        return []
    lines = [f"- {person_line(person, with_id)}" for person in people]
    return ["\n".join([title, *lines])]


def memories_section(
    memories: list[MemoryEntry], now: ClockView, with_ids: bool = False
) -> str:
    """Retrieved memories, oldest first. Ids only when the answer must cite them."""
    if not memories:
        return "You remember nothing special."
    lines = [
        f"- {f'[{memory.id}] ' if with_ids else ''}({_age(memory.tick, now.tick)}) "
        f"{memory.content}"
        for memory in memories
    ]
    return "\n".join(["What you remember:", *lines])


def intentions_section(intentions: list[Intention]) -> str:
    """What the NPC means to do, with ids."""
    if not intentions:
        return "You have no particular intention."
    lines = [f"- ({intention.id}) {intention.text}" for intention in intentions]
    return "\n".join(["Your intentions:", *lines])


def _age(then: int, now: int) -> str:
    elapsed = now - then
    return "just now" if elapsed <= 0 else f"{elapsed}h ago"
