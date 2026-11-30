"""Trace decisions and intentions back to god seeds."""

from village.models.contexts import DecideContext, ReflectContext
from village.models.llm_io import Action
from village.models.provenance import Provenance, merge, provenance
from village.models.social import Intention
from village.world.state import NpcState


def of_decision(npc: NpcState, context: DecideContext, action: Action) -> Provenance:
    """Causes: the intention served, and whatever triggered the decision."""
    causes, visible = [], seeds_in_view(context)
    for intention in context.intentions:
        if intention.id == action.intention_id:
            causes += intention.seed_ids
            visible += intention.exposed_seed_ids
    gatherings = {gathering.id: gathering for gathering in context.gatherings}
    for trigger in context.triggers:
        if trigger.memory_id is not None:
            causes += npc.memories.get(trigger.memory_id).seed_ids
        if trigger.gathering_id in gatherings:
            causes += gatherings[trigger.gathering_id].seed_ids
    return provenance(causes, visible)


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


def seeds_in_view(context: DecideContext | ReflectContext) -> list[str]:
    """Every seed behind something written in the prompt."""
    shown = [*context.memories, *context.intentions, *context.gatherings]
    return merge(*[thing.seed_ids for thing in shown])
