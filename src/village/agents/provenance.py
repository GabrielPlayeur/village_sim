"""Trace decisions and intentions back to the starting facts (seeds)."""

from village.models.contexts import DecideContext, InterviewContext, ReflectContext
from village.models.llm_io import Action
from village.models.provenance import Provenance, merge, provenance
from village.models.social import Intention
from village.world.state import NpcState

ROUTINE_ACTIONS = ("go_to", "do_task")


def of_decision(npc: NpcState, context: DecideContext, action: Action) -> Provenance:
    """Causes: the intention served, and whatever triggered the decision."""
    causes, visible = [], seeds_in_view(context)
    for intention in context.intentions:
        if intention.id == action.intention_id:
            causes += intention.seed_ids
            visible += intention.exposed_seed_ids
    for trigger in context.triggers:
        if trigger.memory_id is not None:
            causes += npc.memories.get(trigger.memory_id).seed_ids
    return provenance(causes, visible)


def carried_seeds(npc: NpcState, action: Action, origin: Provenance) -> list[str]:
    """Seeds an executed action passes on to the memories it creates.

    Routine actions only carry the seeds of the intention they serve. Otherwise a nap
    taken after a whisper would mark everybody who saw it, and soon the whole village.
    """
    if action.type not in ROUTINE_ACTIONS:
        return origin.seed_ids
    served = [i for i in npc.intentions if i.id == action.intention_id]
    return merge(*[intention.seed_ids for intention in served])


def of_intention(
    context: ReflectContext, cited: list[str], previous: Intention | None
) -> Provenance:
    """Causes: the cited memories, and the intention it carries on."""
    causes = [
        seed
        for memory in context.memories
        if memory.id in cited
        for seed in memory.seed_ids
    ]
    visible = seeds_in_view(context)
    if previous is not None:
        causes += previous.seed_ids
        visible += previous.exposed_seed_ids
    return provenance(causes, visible)


def of_answer(context: InterviewContext, cited: list[str]) -> Provenance:
    """Causes: the memories the NPC says its answer comes from."""
    causes = [m.seed_ids for m in context.memories if m.id in cited]
    return provenance(merge(*causes), seeds_in_view(context))


def seeds_in_view(
    context: DecideContext | ReflectContext | InterviewContext,
) -> list[str]:
    """Every seed behind something written in the prompt."""
    shown = [*context.memories, *context.intentions]
    return merge(*[thing.seed_ids for thing in shown])
