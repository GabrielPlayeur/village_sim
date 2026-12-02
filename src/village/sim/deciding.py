"""The decide step: ask triggered NPCs, validate, execute.

The engine settles the choices in a random order, so two NPCs may want the same person.
Whoever loses that race and has nothing to go back to is asked again in the same tick,
and sees who is taken by then (see docs/architecture.md).
"""

import random
from dataclasses import dataclass, field
from typing import Any

from village.agents.contexts import decide_context
from village.agents.controller import Decision
from village.agents.provenance import carried_seeds, of_decision
from village.models.activity import Trigger
from village.models.llm_io import Action
from village.models.provenance import Provenance
from village.sim.activities import (
    abandon_task,
    notice_tasks,
    pause_task,
    start_activity,
)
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
    attempt: int = 1


MAX_ATTEMPTS = 2  # one more decide call after a lost race, never more


@dataclass
class _Tick:
    """The conversations started this tick; who is in them is in `state.talking`."""

    meetings: list[Meeting] = field(default_factory=list)


async def decide_step(
    sim: Simulation, triggers: dict[str, list[Trigger]]
) -> list[Meeting]:
    """Run all decisions of the tick and return the conversations they started."""
    tick = _Tick()
    sim.state.talking.clear()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        missed = await _decide_round(sim, tick, triggers, attempt)
        triggers = {
            npc_id: [*triggers[npc_id], trigger]
            for npc_id, trigger in missed.items()
            # Someone may have started talking to them since.
            if npc_id not in sim.state.talking
        }
        if not triggers:
            break
    return tick.meetings


async def _decide_round(
    sim: Simulation, tick: _Tick, triggers: dict[str, list[Trigger]], attempt: int
) -> dict[str, Trigger]:
    """One round of decisions. Returns, for each NPC left with nothing to do because
    someone else acted first, the trigger that tells it why."""
    npcs = [sim.state.npcs[npc_id] for npc_id in triggers]
    contexts = [
        decide_context(sim.state, sim.settings, npc, triggers[npc.id]) for npc in npcs
    ]
    decisions = await sim.controller.decide(contexts, attempt)
    # Judge every choice against the state its author saw, before anything moves:
    # only then is an invalid action the model's own fault.
    jobs = []
    for npc, context, decision in zip(npcs, contexts, decisions):
        dropped = _drop_unknown_intention(npc, decision.action)
        provenance = of_decision(npc, context, decision.action)
        illegal = check(sim.state, npc, decision.action)
        jobs.append(
            _Job(npc, decision, triggers[npc.id], provenance, dropped, illegal, attempt)
        )
    order = f"{sim.config.scenario.seed}|order|{sim.tick}"
    if attempt > 1:
        order += f"|{attempt}"
    random.Random(order).shuffle(jobs)
    missed = {}
    for job in jobs:
        trigger = _resolve(sim, tick, job)
        if trigger is not None:
            missed[job.npc.id] = trigger
    return missed


def _drop_unknown_intention(npc: NpcState, action: Action) -> dict[str, int]:
    """A wrong intention id does not invalidate the action itself."""
    known = {intention.id for intention in npc.active_intentions}
    if action.intention_id is None or action.intention_id in known:
        return {}
    action.intention_id = None
    return {"unknown_intention": 1}


def _resolve(sim: Simulation, tick: _Tick, job: _Job) -> Trigger | None:
    """Settle one decision: see the outcomes in docs/architecture.md.

    Returns a trigger when the NPC lost a race and is left with nothing to do."""
    npc, requested = job.npc, job.decision.action
    outcome, reason = "executed", None
    executed: Action | None = requested
    if not job.decision.valid:
        outcome, reason, executed = "fallback", "invalid_output", resting()
    elif job.illegal is not None:
        outcome, reason, executed = "illegal", job.illegal, resting()
    elif npc.id in sim.state.talking:
        outcome, reason = "interrupted", "drawn_into_conversation"
        executed = _resume(npc)
    else:
        reason = _conflict(sim, tick, npc, requested)
        if reason is not None:
            outcome, executed = "conflict", _resume(npc)
    _log(sim, job, outcome, reason, executed)
    if outcome == "conflict":
        _remember_conflict(sim, npc, requested, reason)
    if executed is None:
        # A lost race is not a reason to stand still: the NPC will choose again.
        return _missed(sim, requested, reason) if outcome == "conflict" else None
    if executed.type == "continue":
        return None
    if outcome == "executed" and executed.type == "talk_to":
        pause_task(sim, npc)  # talking is a break, not the end of the work
    else:
        abandon_task(sim, npc)
        npc.paused = None
    if outcome == "executed":
        _apply(sim, tick, npc, executed, job.provenance)
    else:
        # A rest that nobody chose is not worth remembering.
        _start_task(sim, npc, executed, is_chosen=False)
    return None


def _resume(npc: NpcState) -> Action | None:
    """Losing a race is not the NPC's fault: it keeps its activity if it has one,
    or stays free (None)."""
    if npc.activity is not None:
        return Action(type="continue")
    return None


def _missed(sim: Simulation, action: Action, reason: str | None) -> Trigger:
    """What an NPC who lost a race is told when it chooses again."""
    if action.type != "talk_to" or action.target not in sim.state.npcs:
        return Trigger(type="missed", detail="What you wanted is no longer possible.")
    target = sim.state.npcs[action.target]
    if reason == "target_busy":
        partner = sim.state.talking.get(target.id)
        busy = (
            f"is now talking with {sim.state.npcs[partner].name}"
            if partner
            else "is busy"
        )
        detail = f"You wanted to talk to {target.name}, but {target.name} {busy}."
    else:
        detail = f"You wanted to talk to {target.name}, but {target.name} has left."
    return Trigger(type="missed", detail=detail, npc=target.id)


def _conflict(
    sim: Simulation, tick: _Tick, npc: NpcState, action: Action
) -> str | None:
    """Was the action legal when chosen, but made impossible by someone else?"""
    if action.type == "talk_to" and action.target in sim.state.talking:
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
    sim: Simulation,
    job: _Job,
    outcome: str,
    reason: str | None,
    executed: Action | None,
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
            continued=executed is not None and executed.type == "continue",
        )
    sim.events.emit(
        sim.tick,
        "action",
        [npc.id] + ([requested.target] if requested.target in sim.state.npcs else []),
        triggers=triggers,
        was_interrupted=npc.activity is not None,
        requested=requested.model_dump(),
        executed=executed and executed.model_dump(),  # None: stayed free
        outcome=outcome,
        reason=reason,
        thought=job.decision.reason,
        call_id=job.decision.call_id,
        intention_id=executed and executed.intention_id,
        attempt=job.attempt,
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
        sim.state.talking |= {npc.id: action.target, action.target: npc.id}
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
