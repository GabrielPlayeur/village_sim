"""The decide step: ask triggered NPCs, validate, execute.

The engine settles the choices in a random order, so two NPCs may want the same person.
Whoever loses that race and has nothing to go back to is asked again in the same tick,
and sees who is taken by then. Joint actions (go_to or do_task with companions) are
settled first: every companion is asked, and does what it answers (see
docs/engine_overview.html).
"""

import random
from dataclasses import dataclass, field
from typing import Any

from village.agents.contexts import decide_context, doing
from village.agents.controller import Decision
from village.agents.provenance import carried_seeds, of_decision
from village.models.activity import Trigger
from village.models.llm_io import Action
from village.models.provenance import Provenance
from village.sim.activities import (
    abandon_task,
    pause_task,
    start_activity,
)
from village.sim.conversation import Meeting, shorten
from village.sim.perception import remember
from village.sim.simulation import Simulation
from village.sim.walking import set_off
from village.world.actions import (
    EVERYONE,
    MAX_TOPIC_WORDS,
    check,
    check_companion,
    destination,
    resting,
)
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
    # Of a joint action: the companions who come. None: not a joint action, or not
    # settled as one (then it is judged as chosen).
    joined: list[str] | None = None
    declined: bool = False  # every companion asked said no
    agreed: bool = False  # agreed in a conversation, not chosen by a decide call


MAX_ATTEMPTS = 2  # one more decide call after a lost race, never more


@dataclass
class _Tick:
    """The conversations started this tick (who is in them is in `state.talking`),
    who has already done something, and who was taken along by someone else."""

    meetings: list[Meeting] = field(default_factory=list)
    acted: set[str] = field(default_factory=set)
    went_along: set[str] = field(default_factory=set)


@dataclass
class _Group:
    """A joint action and its companions: those who chose the same with the leader,
    and those who must be asked."""

    leader: _Job
    agreed: list[_Job] = field(default_factory=list)
    asked: list[str] = field(default_factory=list)
    answers: list[_Job] = field(default_factory=list)


async def decide_step(
    sim: Simulation, triggers: dict[str, list[Trigger]]
) -> list[Meeting]:
    """Run all decisions of the tick and return the conversations they started."""
    tick = _Tick()
    sim.state.talking.clear()
    _carry_out_agreements(sim, tick)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        missed = await _decide_round(sim, tick, triggers, attempt)
        triggers = {
            npc_id: [*triggers.get(npc_id, []), trigger]
            for npc_id, trigger in missed.items()
            # Someone may have started talking to them since.
            if npc_id not in sim.state.talking
        }
        if not triggers:
            break
    return tick.meetings


def _carry_out_agreements(sim: Simulation, tick: _Tick) -> None:
    """Joint actions agreed in a conversation at the previous tick: nobody involved
    is asked again, the choice is made."""
    for npc in sim.state.npcs.values():
        deal = npc.agreement
        if deal is None or deal.leader != npc.id:
            continue
        here = [
            other
            for other in deal.action.companions
            if sim.state.npcs[other].agreement == deal
            and check_companion(sim.state, npc, other) is None
        ]
        action = deal.action.model_copy(update={"companions": here})
        decision = Decision(action, deal.proposal, deal.call_id, True)
        illegal = check(sim.state, npc, action)
        job = _Job(npc, decision, [], Provenance(), {}, illegal, 0, here, agreed=True)
        _resolve(sim, tick, job)
    for npc in sim.state.npcs.values():
        npc.agreement = None


async def _decide_round(
    sim: Simulation, tick: _Tick, triggers: dict[str, list[Trigger]], attempt: int
) -> dict[str, Trigger]:
    """One round of decisions. Returns, for each NPC left with nothing to do because
    someone else acted first, the trigger that tells it why."""
    jobs = await _decide(sim, triggers, attempt)
    order = f"{sim.config.scenario.seed}|order|{sim.tick}"
    if attempt > 1:
        order += f"|{attempt}"
    random.Random(order).shuffle(jobs)
    # Joint actions first, in random order among themselves.
    jobs.sort(key=lambda job: not _wants_company(job))
    groups, superseded = _groups(sim, tick, jobs)
    asked = {other: group for group in groups for other in group.asked}
    answers = await _decide(
        sim,
        {
            other: [_invitation(sim, group.leader, sim.state.npcs[other])]
            for other, group in asked.items()
        },
        attempt,
        invited=True,
    )
    for answer in answers:
        asked[answer.npc.id].answers.append(answer)
    for job in superseded:
        _log(sim, job, "interrupted", "invited", None, interruption=False)
    missed: dict[str, Trigger] = {}

    def settle(job: _Job) -> None:
        trigger = _resolve(sim, tick, job)
        if trigger is not None:
            missed[job.npc.id] = trigger

    # Accepted: the leader goes first and takes them along. Declined: each does what
    # it answered, before anything else, so that what it does is what it chose.
    refusals = []
    for group in groups:
        leader_id = group.leader.npc.id
        accepted = [a for a in group.answers if _accepts(a, leader_id)]
        group.leader.joined = [j.npc.id for j in group.agreed + accepted]
        group.leader.declined = bool(group.answers) and not accepted
        settle(group.leader)
        for job in group.agreed + accepted:
            settle(job)
        refusals += [a for a in group.answers if not _accepts(a, leader_id)]
    taken = {id(job) for group in groups for job in [group.leader, *group.agreed]}
    taken |= {id(job) for job in superseded}
    for job in refusals + [job for job in jobs if id(job) not in taken]:
        settle(job)
    return missed


async def _decide(
    sim: Simulation,
    triggers: dict[str, list[Trigger]],
    attempt: int,
    invited: bool = False,
) -> list[_Job]:
    """Ask the NPCs, and judge every choice against the state its author saw, before
    anything moves: only then is an invalid action the model's own fault."""
    if not triggers:
        return []
    npcs = [sim.state.npcs[npc_id] for npc_id in triggers]
    contexts = [
        decide_context(sim.state, sim.settings, npc, triggers[npc.id]) for npc in npcs
    ]
    decisions = await sim.controller.decide(contexts, attempt, invited)
    jobs = []
    for npc, context, decision in zip(npcs, contexts, decisions):
        dropped = _drop_unknown_intention(npc, decision.action)
        provenance = of_decision(npc, context, decision.action)
        illegal = check(sim.state, npc, decision.action)
        jobs.append(
            _Job(npc, decision, triggers[npc.id], provenance, dropped, illegal, attempt)
        )
    return jobs


def _is_joint(action: Action) -> bool:
    return action.type in ("go_to", "do_task") and bool(action.companions)


def _wants_company(job: _Job) -> bool:
    """A valid and legal joint action."""
    return job.decision.valid and job.illegal is None and _is_joint(job.decision.action)


def _same_request(sim: Simulation, job: _Job, leader: _Job) -> bool:
    """Did `job` already choose what `leader` asks: the same walk, or a task, with
    the leader? Then there is nobody to ask."""
    mine, theirs = job.decision.action, leader.decision.action
    return (
        _wants_company(job)
        and leader.npc.id in mine.companions
        and mine.type == theirs.type
        and (
            mine.type == "do_task"
            or destination(sim.state, mine, job.npc)
            == destination(sim.state, theirs, leader.npc)
        )
    )


def _accepts(answer: _Job, leader: str) -> bool:
    """Accepting an invitation is answering with a joint action with the one who asked."""
    return _wants_company(answer) and leader in answer.decision.action.companions


def _groups(
    sim: Simulation, tick: _Tick, jobs: list[_Job]
) -> tuple[list[_Group], list[_Job]]:
    """The joint actions of the round, in order, with who agrees and who is asked.
    Nobody is in two groups. Also returns the decisions of those who are asked: their
    answer replaces them."""
    deciding = {job.npc.id: job for job in jobs}
    busy = sim.state.talking.keys() | tick.acted | tick.went_along
    claimed: set[str] = set()
    groups, superseded = [], []
    for job in jobs:
        if not _wants_company(job) or job.npc.id in claimed:
            continue
        group = _Group(job)
        claimed.add(job.npc.id)
        for other in dict.fromkeys(job.decision.action.companions):
            if other in claimed or other in busy:
                continue  # taken by someone else: does not come
            claimed.add(other)
            mine = deciding.get(other)
            if mine is not None and _same_request(sim, mine, job):
                group.agreed.append(mine)
                continue
            group.asked.append(other)
            if mine is not None:
                superseded.append(mine)
        groups.append(group)
    return groups, superseded


def _invitation(sim: Simulation, job: _Job, invitee: NpcState) -> Trigger:
    """What an invited one is told: what is asked, with whom, why, and what saying yes
    would make it give up. Without the cost, 151 of 155 invitations were accepted."""
    action, asker = job.decision.action, job.npc
    who = "you"
    if len(action.companions) > 1:
        who = f"{_names(sim, action.companions)} (you among them)"
    if action.type == "go_to":
        place = sim.state.location_name(destination(sim.state, action, asker) or "")
        asked = f"{asker.name} asks {who} to go to {place} together."
    else:
        asked = f"{asker.name} asks {who} to join in {action.task}."
    why = job.decision.reason.strip()
    if why:
        asked += f' {asker.name}\'s reason: "{why}"'
    asked += _given_up(sim, invitee)
    asked += (
        f' To accept, answer {action.type} with "{asker.id}" in companions; '
        "any other action is a no. You are free to refuse."
    )
    return Trigger(type="invited", detail=asked, npc=asker.id)


def _given_up(sim: Simulation, npc: NpcState) -> str:
    """What going along would cost: the task under way, or else the plan of the hour."""
    activity = npc.activity
    if activity is not None and activity.is_visible and activity.remaining(sim.tick):
        left = activity.remaining(sim.tick)
        return f" Saying yes means leaving {activity.label} ({left}h left)."
    slot = npc.plan_slot(sim.tick)
    if slot is not None:
        return f" Saying yes means putting off your plan: {slot.activity}."
    return ""


def _drop_unknown_intention(npc: NpcState, action: Action) -> dict[str, int]:
    """A wrong intention id does not invalidate the action itself."""
    known = {intention.id for intention in npc.active_intentions}
    if action.intention_id is None or action.intention_id in known:
        return {}
    action.intention_id = None
    return {"unknown_intention": 1}


def _resolve(sim: Simulation, tick: _Tick, job: _Job) -> Trigger | None:
    """Settle one decision: see the outcomes in docs/engine_overview.html.

    Returns a trigger when the NPC lost a race and is left with nothing to do."""
    npc, requested = job.npc, job.decision.action
    outcome, reason = "executed", "agreed" if job.agreed else None
    executed: Action | None = requested
    if job.joined is not None:
        executed = requested.model_copy(update={"companions": job.joined})
    if not job.decision.valid:
        outcome, reason, executed = "fallback", "invalid_output", resting()
    elif job.illegal is not None:
        outcome, reason, executed = "illegal", job.illegal, resting()
        if _walks_to_someone_here(job):
            executed = _resume(npc)  # told why, it chooses again
    elif npc.id in sim.state.talking:
        outcome, reason = "interrupted", "drawn_into_conversation"
        executed = _resume(npc)
    elif npc.id in tick.went_along:
        outcome, reason = "interrupted", "taken_along"
        executed = _resume(npc)
    else:
        assert executed is not None
        conflict = _conflict(sim, tick, npc, executed)
        if conflict is None and job.joined == [] and _is_joint(requested):
            conflict = "companion_declined" if job.declined else "companion_busy"
        if conflict is not None:
            outcome, reason, executed = "conflict", conflict, _resume(npc)
    if (
        outcome == "executed"
        and executed
        and executed.type == "go_to"
        and executed.target
    ):
        # Logged and walked as a walk to the place where that person is now.
        place = destination(sim.state, executed, npc)
        executed = executed.model_copy(update={"location": place})
    _log(sim, job, outcome, reason, executed)
    if outcome == "conflict":
        _remember_conflict(sim, npc, requested, reason)
    if executed is None:
        # A lost race is not a reason to stand still: the NPC will choose again.
        return _missed(sim, requested, reason) if outcome != "executed" else None
    if executed.type == "continue":
        return None
    if outcome == "executed":
        tick.acted.add(npc.id)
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


def _walks_to_someone_here(job: _Job) -> bool:
    """A go_to whose target is already here: the model meant "talk to them" or "take
    them along". A first try gets a second one instead of an imposed rest."""
    action = job.decision.action
    return (
        job.illegal == "already_here"
        and action.type == "go_to"
        and action.target is not None
        and job.attempt < MAX_ATTEMPTS
    )


def _resume(npc: NpcState) -> Action | None:
    """Losing a race is not the NPC's fault: it keeps its activity if it has one,
    or stays free (None)."""
    if npc.activity is not None:
        return Action(type="continue")
    return None


def _missed(sim: Simulation, action: Action, reason: str | None) -> Trigger:
    """What an NPC who lost a race is told when it chooses again."""
    if action.type == "go_to" and reason == "already_here" and action.target:
        name = sim.state.npcs[action.target].name
        detail = (
            f"You meant to go to {name}, but {name} is here: talk_to {name}, or go_to "
            f"a place with {name} among the companions."
        )
        return Trigger(type="missed", detail=detail, npc=action.target)
    if action.type in ("go_to", "do_task") and action.companions:
        names = _names(sim, action.companions)
        wanted = (
            f"go to {sim.state.location_name(destination(sim.state, action) or '')}"
            if action.type == "go_to"
            else action.task
        )
        if reason == "companion_declined":
            busy = [
                f"{sim.state.npcs[o].name} is {d}"
                for o in action.companions
                if (d := doing(sim.state, sim.state.npcs[o]))
            ]
            now = f" ({'; '.join(busy)})" if busy else ""
            detail = (
                f"You asked {names} to {wanted} with you, but no one wanted to{now}."
            )
        else:
            why = "left" if reason == "companion_not_here" else "got busy"
            detail = f"You wanted to {wanted} with {names}, but they {why}."
        return Trigger(type="missed", detail=detail)
    if action.target not in sim.state.npcs:
        return Trigger(type="missed", detail="What you wanted is no longer possible.")
    target = sim.state.npcs[action.target]
    if reason == "target_busy":
        busy = sim.state.talking_label(target.id)
        busy = f"is now {busy}" if busy else "is busy"
        detail = f"You wanted to talk to {target.name}, but {target.name} {busy}."
    else:
        detail = f"You wanted to talk to {target.name}, but {target.name} has left."
    return Trigger(type="missed", detail=detail, npc=target.id)


def _names(sim: Simulation, ids: list[str]) -> str:
    names = [sim.state.npcs[i].name for i in ids if i in sim.state.npcs]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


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
    gone = reason in ("target_not_here", "companion_not_here")
    if action.type == "go_to" and reason == "already_here" and action.target:
        text = f"I meant to go to {sim.state.npcs[action.target].name}, who came here."
    elif action.type in ("go_to", "do_task"):
        names = _names(sim, action.companions)
        if reason == "companion_declined":
            text = f"I asked {names} to come along, but no one wanted to."
        else:
            text = f"I wanted {names} to come along, but they were busy."
    elif action.target == EVERYONE:
        text = "I wanted to speak to everyone, but too few people were left."
    else:
        target = sim.state.npcs[action.target].name
        why = "already gone" if gone else "busy with someone else"
        text = f"I looked for {target}, who was {why}."
    remember(sim, npc, "own_action", text, npc.id)


def _log(
    sim: Simulation,
    job: _Job,
    outcome: str,
    reason: str | None,
    executed: Action | None,
    interruption: bool = True,
) -> None:
    npc, requested = job.npc, job.decision.action
    triggers = [trigger.model_dump() for trigger in job.triggers]
    if npc.activity is not None and interruption:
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
        [npc.id]
        + ([requested.target] if requested.target in sim.state.npcs else [])
        + [o for o in requested.companions if o in sim.state.npcs],
        triggers=triggers,
        was_interrupted=npc.activity is not None,
        requested=requested.model_dump(),
        executed=executed and executed.model_dump(),  # None: stayed free
        outcome=outcome,
        reason=reason,
        thought=job.decision.reason,
        # An agreed action comes from a speak line, which its utterance event logs.
        call_id=None if job.agreed else job.decision.call_id,
        agreed_in=job.decision.call_id if job.agreed else None,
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
        if action.examine:
            sim.examinations.append((npc.id, action))
        company = _take_along(sim, tick, action.companions)
        for worker in [npc, *company]:
            others = [w.id for w in [npc, *company] if w is not worker]
            _start_task(sim, worker, action, seed_ids=seeds, companions=others)
        return
    if action.type == "go_to":
        assert action.location is not None
        walkers = [npc, *_take_along(sim, tick, action.companions)]
        set_off(sim, walkers, action.location, seeds, action.intention_id)
        return
    topic = shorten(action.topic or "", MAX_TOPIC_WORDS)
    tick.meetings.append(
        Meeting(npc.id, action.target, topic, provenance, action.intention_id)
    )
    if action.target == EVERYONE:  # one line said aloud, nobody answers now
        sim.state.talking[npc.id] = EVERYONE
    else:
        sim.state.talking |= {npc.id: action.target, action.target: npc.id}
    start_activity(sim, npc, action.type, intention_id=action.intention_id)


def _take_along(sim: Simulation, tick: _Tick, others: list[str]) -> list[NpcState]:
    """The companions of a joint walk or task drop what they were doing."""
    company = []
    for other in others:
        companion = sim.state.npcs[other]
        abandon_task(sim, companion)
        companion.paused = None
        tick.went_along.add(companion.id)
        company.append(companion)
    return company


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
