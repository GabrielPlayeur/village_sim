"""The decide step: ask triggered NPCs, validate, execute."""

import random
from dataclasses import dataclass, field

from village.agents.contexts import decide_context
from village.agents.controller import Decision
from village.models.activity import Trigger
from village.models.llm_io import Action
from village.sim.activities import start_activity
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation
from village.sim.triggers import queue_arrival
from village.world.actions import check, execute
from village.world.state import NpcState


@dataclass
class Meeting:
    """A conversation to run this tick."""

    initiator: str
    target: str


@dataclass
class _Tick:
    """Who is already taken by a conversation this tick."""

    meetings: list[Meeting] = field(default_factory=list)
    engaged: set[str] = field(default_factory=set)


async def decide_step(
    sim: Simulation, triggers: dict[str, list[Trigger]]
) -> list[Meeting]:
    """Run all decisions of the tick and return the conversations they started."""
    npcs = [sim.state.npcs[npc_id] for npc_id in triggers]
    contexts = [
        decide_context(
            sim.state,
            sim.graph,
            sim.clock,
            sim.settings,
            npc,
            triggers[npc.id],
            sim.tick,
        )
        for npc in npcs
    ]
    decisions = await sim.controller.decide(contexts)
    dropped = {
        npc.id: _drop_unknown_intention(npc, decision.action)
        for npc, decision in zip(npcs, decisions)
    }
    # Judge every choice against the state its author saw, before anything moves:
    # only then is an invalid action the model's own fault.
    jobs = [
        (npc, decision, check(sim.state, sim.graph, npc, decision.action))
        for npc, decision in zip(npcs, decisions)
    ]
    random.Random(f"{sim.config.scenario.seed}|order|{sim.tick}").shuffle(jobs)
    tick = _Tick()
    for npc, decision, illegal in jobs:
        _resolve(sim, tick, npc, decision, illegal, triggers[npc.id], dropped[npc.id])
    return tick.meetings


def _resolve(
    sim: Simulation,
    tick: _Tick,
    npc: NpcState,
    decision: Decision,
    illegal: str | None,
    triggers: list[Trigger],
    dropped: dict[str, int],
) -> None:
    """Settle one decision: executed, illegal, conflict or interrupted."""
    previous, requested = npc.activity, decision.action
    outcome, reason, executed = "executed", None, requested
    if illegal is not None:
        outcome, reason, executed = "illegal", illegal, Action(type="rest", duration=1)
    elif npc.id in tick.engaged:
        outcome, reason = "interrupted", "drawn_into_conversation"
        executed = _resume(npc)
    else:
        reason = _conflict(sim, tick, npc, requested)
        if reason is not None:
            outcome, executed = "conflict", _resume(npc)

    if previous is not None:
        sim.events.emit(
            sim.tick,
            "activity_interrupted",
            [npc.id],
            activity=previous.model_dump(),
            remaining=previous.remaining(sim.tick),
            triggers=[t.model_dump() for t in triggers],
            continued=executed.type == "continue",
        )
    sim.events.emit(
        sim.tick,
        "action",
        [npc.id] + ([requested.target] if requested.target in sim.state.npcs else []),
        triggers=[t.model_dump() for t in triggers],
        was_interrupted=previous is not None,
        requested=requested.model_dump(),
        executed=executed.model_dump(),
        outcome=outcome,
        reason=reason,
        thought=decision.reason,
        call_id=decision.call_id,
        intention_id=executed.intention_id,
        dropped=dropped,
    )
    if outcome == "conflict":
        _remember_conflict(sim, npc, requested, reason)
    _apply(sim, tick, npc, executed, silent=outcome != "executed")


def _drop_unknown_intention(npc: NpcState, action: Action) -> dict[str, int]:
    """A wrong intention id does not invalidate the action itself."""
    known = {intention.id for intention in npc.active_intentions}
    if action.intention_id is None or action.intention_id in known:
        return {}
    action.intention_id = None
    return {"unknown_intention": 1}


def _remember_conflict(
    sim: Simulation, npc: NpcState, action: Action, reason: str | None
) -> None:
    """Without this, an NPC would not know why its attempt led to nothing."""
    why = "busy with someone else" if reason == "target_busy" else "already gone"
    target = sim.state.npcs[action.target].name
    remember(sim, npc, "own_action", f"I looked for {target}, who was {why}.", npc.id)


def _resume(npc: NpcState) -> Action:
    """Losing a race is not the NPC's fault: it keeps its activity if it has one."""
    if npc.activity is not None:
        return Action(type="continue")
    return Action(type="rest", duration=1)


def _conflict(
    sim: Simulation, tick: _Tick, npc: NpcState, action: Action
) -> str | None:
    """Was the action legal when chosen, but made impossible by someone else?"""
    if action.type == "talk_to" and action.target in tick.engaged:
        return "target_busy"
    return check(sim.state, sim.graph, npc, action)


def _apply(
    sim: Simulation, tick: _Tick, npc: NpcState, action: Action, silent: bool
) -> None:
    if action.type == "continue":
        return
    effect = execute(sim.state, npc, action)
    start_activity(sim, npc, action.type, action.duration or 1, action.intention_id)
    if action.type == "talk_to":
        tick.meetings.append(Meeting(npc.id, action.target))
        tick.engaged |= {npc.id, action.target}
        return  # the conversation itself will be remembered
    if silent:
        return
    remember(sim, npc, "own_action", effect.own_memory, npc.id)
    for location, text in effect.witnessed:
        witness(sim, location, text, npc.id, exclude=(npc.id,))
    if action.type == "go_to":
        queue_arrival(sim, npc)
