"""The action catalogue: what is legal, and what moving looks like.

To add an action: extend `ActionType`, then `_CHECKS` and `legal_actions`, and say what it
does in `sim/deciding.py`.
"""

from collections.abc import Callable

from village.models.llm_io import Action
from village.world.state import NpcState, WorldState

MIN_DURATION = 1
MAX_DURATION = 8
MAX_TASK_WORDS = 12
MAX_TOPIC_WORDS = 10  # longer topics are cut: they are repeated in memories and prompts
EVERYONE = "everyone"  # talk_to target: say one line aloud to all who are here
MIN_AUDIENCE = 2  # to speak to one person, talk to that person


def resting() -> Action:
    """The one-tick rest imposed when an action cannot happen."""
    return Action(type="do_task", task="resting", task_kind="rest", duration=1)


def check(state: WorldState, npc: NpcState, action: Action) -> str | None:
    """Return None if the action is legal right now, else a short reason code."""
    return _CHECKS[action.type](state, npc, action)


def _check_continue(state: WorldState, npc: NpcState, action: Action) -> str | None:
    if npc.activity is None or npc.activity.remaining(state.tick) == 0:
        return "nothing_to_continue"
    return None


def destination(
    state: WorldState, action: Action, walker: NpcState | None = None
) -> str | None:
    """Where a go_to leads: where the person named in target is now, else the place.
    A target already beside the walker, with a place given, means "go there with them"
    (how invitations were answered: 44 imposed rests in one run), so the place wins."""
    if action.target in state.npcs:
        there = state.npcs[action.target].location
        if walker is None or there != walker.location or action.location is None:
            return there
    return action.location


def _check_go_to(state: WorldState, npc: NpcState, action: Action) -> str | None:
    if action.target == npc.id:
        return "target_is_self"
    if action.target is not None and action.target not in state.npcs:
        return "unknown_target"
    place = destination(state, action, npc)
    if place is None:
        return "missing_location"
    if place not in {loc.id for loc in state.world.locations}:
        return "unknown_location"
    if place == npc.location:
        return "already_here"
    return _check_companions(state, npc, action)


def _check_companions(state: WorldState, npc: NpcState, action: Action) -> str | None:
    for other in action.companions:
        reason = check_companion(state, npc, other)
        if reason is not None:
            return reason
    return None


def check_companion(state: WorldState, npc: NpcState, other: str) -> str | None:
    """Can `npc` ask `other` to come along or join in? Only someone here, awake and
    not in a conversation: nobody is asked from afar."""
    if other == npc.id:
        return "companion_is_self"
    if other not in state.npcs:
        return "unknown_companion"
    if state.npcs[other].location != npc.location:
        return "companion_not_here"
    if state.npcs[other].is_asleep:
        return "companion_asleep"
    if other in state.talking:
        return "companion_busy"
    return None


def audience(state: WorldState, npc: NpcState) -> list[NpcState]:
    """Who hears a line said to everyone: all who are here and awake."""
    return [o for o in state.at(npc.location, (npc.id,)) if not o.is_asleep]


def _check_talk_to(state: WorldState, npc: NpcState, action: Action) -> str | None:
    if action.target is None:
        return "missing_target"
    if action.target == EVERYONE:
        if len(audience(state, npc)) < MIN_AUDIENCE:
            return "too_few_listeners"
        return None if (action.topic or "").strip() else "missing_topic"
    if action.target == npc.id:
        return "target_is_self"
    if action.target not in state.npcs:
        return "unknown_target"
    target = state.npcs[action.target]
    if target.location != npc.location:
        return "target_not_here"
    if target.id in state.talking:
        return "target_busy"
    if not (action.topic or "").strip():
        return "missing_topic"
    return None


def _check_do_task(state: WorldState, npc: NpcState, action: Action) -> str | None:
    # Whether the task makes sense is for a judge to say, not for the engine.
    words = (action.task or "").split()
    if not words:
        return "missing_task"
    if len(words) > MAX_TASK_WORDS:
        return "task_too_long"
    if action.task_kind is None:
        return "missing_task_kind"
    if action.duration is None:
        return "missing_duration"
    if not MIN_DURATION <= action.duration <= MAX_DURATION:
        return "bad_duration"
    return _check_companions(state, npc, action)


_CHECKS: dict[str, Callable[[WorldState, NpcState, Action], str | None]] = {
    "continue": _check_continue,
    "go_to": _check_go_to,
    "talk_to": _check_talk_to,
    "do_task": _check_do_task,
}


def legal_actions(state: WorldState, npc: NpcState) -> list[Action]:
    """All legal actions, as templates: topics, tasks and durations are left open."""
    resume = Action(type="continue")
    actions = [resume] if check(state, npc, resume) is None else []
    for place in state.world.locations:
        if place.id != npc.location:
            actions.append(Action(type="go_to", location=place.id))
    for other in state.npcs.values():
        if other.id != npc.id and other.location != npc.location:
            actions.append(Action(type="go_to", target=other.id))
    for other in state.at(npc.location, exclude=(npc.id,)):
        if check_companion(state, npc, other.id) is None:
            actions.append(Action(type="go_to", companions=[other.id]))
    for other in state.at(npc.location, exclude=(npc.id,)):
        if (
            check(state, npc, Action(type="talk_to", target=other.id, topic="-"))
            is None
        ):
            actions.append(Action(type="talk_to", target=other.id))
    to_all = Action(type="talk_to", target=EVERYONE, topic="-")
    if check(state, npc, to_all) is None:
        actions.append(Action(type="talk_to", target=EVERYONE))
    actions.append(Action(type="do_task"))
    for other in state.at(npc.location, exclude=(npc.id,)):
        if check_companion(state, npc, other.id) is None:
            actions.append(Action(type="do_task", companions=[other.id]))
    return actions
