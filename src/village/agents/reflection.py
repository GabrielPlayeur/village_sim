"""Validate a `reflect` output and apply it to the NPC.

Invalid references are dropped and counted rather than failing the whole output:
one wrong id should not cost an NPC its entire night of thinking.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from village.agents.provenance import of_intention
from village.models.contexts import Named, ReflectContext
from village.models.llm_io import PlanItem, ReflectOutput
from village.models.provenance import Provenance
from village.models.social import Intention, Opinion, PlanSlot
from village.world.clock import PERIODS, Clock
from village.world.state import NpcState

MAX_INTENTIONS = 3
MIN_SLOTS = 3
MAX_SLOTS = 5
AFFINITY_LIMIT = 5


@dataclass
class ReflectionResult:
    """What changed, and how many references were dropped for each reason."""

    opinion_changes: list[dict[str, Any]] = field(default_factory=list)
    dropped: Counter[str] = field(default_factory=Counter)


def apply_reflection(
    npc: NpcState, context: ReflectContext, output: ReflectOutput, clock: Clock
) -> ReflectionResult:
    """Update the NPC's opinions, intentions and plan for the next day."""
    result = ReflectionResult()
    people, places = ids_by_name(context.people), ids_by_name(context.locations)
    for update in output.opinions:
        update.npc = people.get(_key(update.npc), update.npc)
    for item in output.plan:
        item.location = places.get(_key(item.location), item.location)
        if item.with_npc is not None:
            item.with_npc = people.get(_key(item.with_npc), item.with_npc)
    _apply_opinions(npc, output, result)
    references = _apply_intentions(npc, context, output, result)
    locations = {location.id for location in context.locations}
    npc.plan = _build_plan(npc, output, locations, references, clock, context, result)
    return result


def ids_by_name(things: list[Named]) -> dict[str, str]:
    """Id of each thing, found by its id or by its display name: models often write
    "the Copper Kettle tavern" or "Mara" where the id is tavern or mara."""
    return {_key(text): t.id for t in things for text in (t.id, t.name)}


def _key(text: str) -> str:
    # "Pip (pip)", as the prompt lists people: the id in brackets is the reference.
    bracketed = re.fullmatch(r".*\(([^()]+)\)\s*", text)
    key = (bracketed[1] if bracketed else text).strip().lower().replace("_", " ")
    return key.removeprefix("the ")


def _apply_opinions(
    npc: NpcState, output: ReflectOutput, result: ReflectionResult
) -> None:
    for update in output.opinions:
        old = npc.opinions.get(update.npc)
        if old is None:  # unknown, or the NPC itself
            result.dropped["opinion_unknown_npc"] += 1
            continue
        affinity = max(-AFFINITY_LIMIT, min(AFFINITY_LIMIT, update.affinity))
        result.dropped["affinity_clamped"] += affinity != update.affinity
        npc.opinions[update.npc] = Opinion(affinity=affinity, note=update.note)
        result.opinion_changes.append(
            {
                "npc": update.npc,
                "old": old.affinity,
                "new": affinity,
                "note": update.note,
            }
        )


def _apply_intentions(
    npc: NpcState,
    context: ReflectContext,
    output: ReflectOutput,
    result: ReflectionResult,
) -> dict[str, str]:
    """Return the references a plan slot may use: active ids and new_1, new_2, ..."""
    shown_memories = {memory.id for memory in context.memories}
    previous = {i.id: i for i in npc.intentions if i.active}
    for intention in previous.values():
        intention.active = False
    result.dropped["too_many_intentions"] += max(
        0, len(output.intentions) - MAX_INTENTIONS
    )
    references: dict[str, str] = {}
    for position, update in enumerate(output.intentions[:MAX_INTENTIONS], start=1):
        cited = [m for m in update.because_memory_ids if m in shown_memories]
        result.dropped["unknown_memory"] += len(update.because_memory_ids) - len(cited)
        intention = previous.pop(update.continues or "", None)
        origin = of_intention(context, cited, intention)
        if intention is None:
            result.dropped["unknown_continued_intention"] += (
                update.continues is not None
            )
            intention = new_intention(npc, update.text, context.clock.day, origin)
        intention.active = True
        intention.text = update.text
        intention.seed_ids = origin.seed_ids
        intention.exposed_seed_ids = origin.exposed_seed_ids
        intention.because_memory_ids = list(
            dict.fromkeys(intention.because_memory_ids + cited)
        )
        references[intention.id] = references[f"new_{position}"] = intention.id
    return references


def new_intention(
    npc: NpcState,
    text: str,
    day: int,
    provenance: Provenance,
) -> Intention:
    """Create an intention with the next free id of that day."""
    number = 1 + sum(intention.day == day for intention in npc.intentions)
    intention = Intention(
        id=f"int_{npc.id}_{day}_{number}",
        npc=npc.id,
        text=text,
        day=day,
        **provenance.model_dump(),
    )
    npc.intentions.append(intention)
    return intention


def _build_plan(
    npc: NpcState,
    output: ReflectOutput,
    locations: set[str],
    references: dict[str, str],
    clock: Clock,
    context: ReflectContext,
    result: ReflectionResult,
) -> list[PlanSlot]:
    items = output.plan[:MAX_SLOTS]
    result.dropped["too_many_plan_slots"] += len(output.plan) - len(items)
    kept = [item for item in items if item.location in locations]
    result.dropped["plan_unknown_location"] += len(items) - len(kept)
    result.dropped["too_few_plan_slots"] += len(output.plan) < MIN_SLOTS
    for item in kept:
        if item.with_npc is not None and item.with_npc not in npc.opinions:
            item.with_npc = None
            result.dropped["plan_unknown_npc"] += 1
        if item.intention_id is not None:
            resolved = references.get(item.intention_id)
            result.dropped["plan_unknown_intention"] += resolved is None
            item.intention_id = resolved
    return _place_on_clock(kept, context.clock.day + 1, clock)


def _place_on_clock(items: list[PlanItem], day: int, clock: Clock) -> list[PlanSlot]:
    """Slots of the same period share it evenly, in the order they were written."""
    slots = []
    for period in PERIODS:
        group = [item for item in items if item.time_of_day == period]
        start, length = clock.period_start(day, period), clock.period_length
        for n, item in enumerate(group):
            slots.append(
                PlanSlot(
                    day=day,
                    start_tick=start + length * n // len(group),
                    end_tick=start + length * (n + 1) // len(group),
                    **item.model_dump(),
                )
            )
    return slots
