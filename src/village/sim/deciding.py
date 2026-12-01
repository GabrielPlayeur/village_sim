"""The decide step: ask triggered NPCs, validate, execute."""

import random
from dataclasses import dataclass, field
from typing import Any

from village.agents.contexts import decide_context
from village.agents.controller import Decision
from village.agents.provenance import carried_seeds, of_decision
from village.models.activity import Trigger
from village.models.llm_io import Action
from village.models.provenance import Provenance
from village.sim.activities import abandon_task, notice_tasks, start_activity
from village.sim.conversation import Meeting
from village.sim.perception import remember, witness
from village.sim.simulation import Simulation
from village.sim.triggers import queue_arrival
from village.world.actions import check, resting
from village.world.state import NpcState


@dataclass
class _Job:
    """One decision to settle."""

    npc: NpcState
    decision: Decision
    triggers: list[Trigger]
    provenance: Provenance
    dropped: dict[str, int]
    illegal: str | None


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
        decide_context(sim.state, sim.settings, npc, triggers[npc.id]) for npc in npcs
    ]
    decisions = await sim.controller.decide(contexts)
    # Judge every choice against the state its author saw, before anything moves:
    # only then is an invalid action the model's own fault.
    jobs = []
    for npc, context, decision in zip(npcs, contexts, decisions):
        dropped = _drop_unknown_intention(npc, decision.action)
        provenance = of_decision(npc, context, decision.action)
        illegal = check(sim.state, npc, decision.action)
        jobs.append(_Job(npc, decision, triggers[npc.id], provenance, dropped, illegal))
    random.Random(f"{sim.config.scenario.seed}|order|{sim.tick}").shuffle(jobs)
    tick = _Tick()
    for job in jobs:
        _resolve(sim, tick, job)
    return tick.meetings


def _drop_unknown_intention(npc: NpcState, action: Action) -> dict[str, int]:
    """A wrong intention id does not invalidate the action itself."""
    known = {intention.id for intention in npc.active_intentions}
    if action.intention_id is None or action.intention_id in known:
        return {}
    action.intention_id = None
    return {"unknown_intention": 1}


def _resolve(sim: Simulation, tick: _Tick, job: _Job) -> None:
    """Settle one decision: see the outcomes in docs/architecture.md."""
    npc, requested = job.npc, job.decision.action
    outcome, reason, executed = "executed", None, requested
    if not job.decision.valid:
        outcome, reason, executed = "fallback", "invalid_output", resting()
    elif job.illegal is not None:
        outcome, reason, executed = "illegal", job.illegal, resting()
    elif npc.id in tick.engaged:
        outcome, reason = "interrupted", "drawn_into_conversation"
        executed = _resume(npc)
    else:
        reason = _conflict(sim, tick, npc, requested)
        if reason is not None:
            outcome, executed = "conflict", _resume(npc)
    _log(sim, job, outcome, reason, executed)
    if outcome == "conflict":
        _remember_conflict(sim, npc, requested, reason)
    if executed.type == "continue":
        return
    abandon_task(sim, npc)
    if outcome == "executed":
        _apply(sim, tick, npc, executed, job.provenance)
    else:
        # A rest that nobody chose is not worth remembering.
        _start_task(sim, npc, executed, is_chosen=False)


def _resume(npc: NpcState) -> Action:
    """Losing a race is not the NPC's fault: it keeps its activity if it has one."""
    if npc.activity is not None:
        return Action(type="continue")
    return resting()


def _conflict(
    sim: Simulation, tick: _Tick, npc: NpcState, action: Action
) -> str | None:
    """Was the action legal when chosen, but made impossible by someone else?"""
    if action.type == "talk_to" and action.target in tick.engaged:
        return "target_busy"
    return check(sim.state, npc, action)


def _remember_conflict(
    sim: Simulation, npc: NpcState, action: Action, reason: str | None
) -> None:
    """Without this, an NPC would not know why its attempt led to nothing."""
    why = "busy with someone else" if reason == "target_busy" else "already gone"
    target = sim.state.npcs[action.target].name
    remember(sim, npc, "own_action", f"I looked for {target}, who was {why}.", npc.id)


def _log(
    sim: Simulation, job: _Job, outcome: str, reason: str | None, executed: Action
) -> None:
    npc, requested = job.npc, job.decision.action
    triggers = [trigger.model_dump() for trigger in job.triggers]
    if npc.activity is not None:
        sim.events.emit(
            sim.tick,
            "activity_interrupted",
            [npc.id],
            activity=npc.activity.model_dump(),
            remaining=npc.activity.remaining(sim.tick),
            triggers=triggers,
            continued=executed.type == "continue",
        )
    sim.events.emit(
        sim.tick,
        "action",
        [npc.id] + ([requested.target] if requested.target in sim.state.npcs else []),
        triggers=triggers,
        was_interrupted=npc.activity is not None,
        requested=requested.model_dump(),
        executed=executed.model_dump(),
        outcome=outcome,
        reason=reason,
        thought=job.decision.reason,
        call_id=job.decision.call_id,
        intention_id=executed.intention_id,
        dropped=job.dropped,
        **job.provenance.model_dump(),
    )


def _apply(
    sim: Simulation, tick: _Tick, npc: NpcState, action: Action, provenance: Provenance
) -> None:
    """Carry out a valid action, and let people see it."""
    seeds = carried_seeds(npc, action, provenance)
    if action.type == "do_task":
        _start_task(sim, npc, action, seed_ids=seeds)
        return
    if action.type == "go_to":
        _move(sim, npc, action.location, seeds)
    else:
        tick.meetings.append(
            Meeting(
                npc.id, action.target, action.topic, provenance, action.intention_id
            )
        )
        tick.engaged |= {npc.id, action.target}
    # After moving, so that the activity is logged at the place it happens.
    start_activity(sim, npc, action.type, intention_id=action.intention_id)


def _start_task(sim: Simulation, npc: NpcState, action: Action, **details: Any) -> None:
    start_activity(
        sim,
        npc,
        "task",
        action.duration or 1,
        task=action.task,
        task_kind=action.task_kind,
        intention_id=action.intention_id,
        **details,
    )


def _move(sim: Simulation, npc: NpcState, goal: str, seeds: list[str]) -> None:
    start = npc.location
    npc.location = goal
    origin, destination = map(sim.state.location_name, (start, goal))
    walked = f"I went from {origin} to {destination}."
    remember(sim, npc, "own_action", walked, npc.id, seed_ids=seeds)
    for location, text in (
        (start, f"{npc.name} left for {destination}."),
        (goal, f"{npc.name} arrived from {origin}."),
    ):
        witness(sim, location, text, npc.id, (npc.id,), seed_ids=seeds)
    notice_tasks(sim, npc)
    queue_arrival(sim, npc)
