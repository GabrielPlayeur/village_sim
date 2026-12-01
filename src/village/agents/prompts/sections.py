"""Text blocks shared by several prompts."""

from village.models.content import PromptStyle
from village.models.contexts import ClockView, Named, PersonView
from village.models.memory import MemoryEntry
from village.models.social import Intention
from village.models.village import Character, Role


def card_section(card: Character, role: Role, style: PromptStyle) -> str:
    """Who the NPC is. The short style keeps one line."""
    traits = ", ".join(card.traits)
    if style == "short":
        secret = f" Secret: {card.secret}" if card.secret else ""
        return (
            f"You are {card.name}, {card.age}, {role.name}. {traits}. "
            f"Goal: {card.goals[0]}.{secret}"
        )
    lines = [
        f"You are {card.name}, {card.age}, {role.name} in a small medieval village.",
        role.description,
        f"Your story: {card.backstory}",
        f"Personality: {traits}.",
        f"How you speak: {card.speech_style}",
        "Your goals:",
        *[f"- {goal}" for goal in card.goals],
    ]
    if card.secret:
        lines.append(f"Your secret: {card.secret}")
    lines.append(f"What you cannot know: {card.knowledge_limits}")
    return "\n".join(lines)


def situation_section(situation: str) -> list[str]:
    """What everybody in the village knows, if the scenario says anything."""
    return [f"What everybody knows: {situation}"] if situation else []


def clock_line(clock: ClockView) -> str:
    """The date and time."""
    return f"It is day {clock.day}, {clock.time_of_day}."


def named(thing: Named) -> str:
    """Display name with the id the model must use in its answer."""
    return f"{thing.name} ({thing.id})"


def named_list(things: list[Named]) -> str:
    """Comma-separated names, or 'none'."""
    return ", ".join(named(thing) for thing in things) or "none"


def person_line(person: PersonView) -> str:
    """One other NPC, with the speaker's opinion of them."""
    return (
        f"{named(person)}, {person.role}: affinity {person.affinity:+d}. {person.note}"
    )


def people_section(people: list[PersonView]) -> str:
    """Everyone present."""
    if not people:
        return "Nobody else is here."
    return "\n".join(["People here:", *[f"- {person_line(p)}" for p in people]])


def opinions_section(title: str, people: list[PersonView]) -> list[str]:
    """Opinions of people who are not in the conversation or not here."""
    if not people:
        return []
    return ["\n".join([title, *[f"- {person_line(person)}" for person in people]])]


def memories_section(memories: list[MemoryEntry], now: ClockView) -> str:
    """Retrieved memories, oldest first."""
    if not memories:
        return "You remember nothing special."
    lines = [
        f"- ({_age(memory.tick, now.tick)}) {memory.content}" for memory in memories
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
