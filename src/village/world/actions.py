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


def _check_go_to(state: WorldState, npc: NpcState, action: Action) -> str | None:
    if action.location is None:
        return "missing_location"
    if not state.graph.are_adjacent(npc.location, action.location):
        return "not_adjacent"
    return None


def _check_talk_to(state: WorldState, npc: NpcState, action: Action) -> str | None:
    if action.target is None:
        return "missing_target"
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
    return None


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
    for place in state.graph.neighbors(npc.location):
        actions.append(Action(type="go_to", location=place))
    for other in state.at(npc.location, exclude=(npc.id,)):
        if (
            check(state, npc, Action(type="talk_to", target=other.id, topic="-"))
            is None
        ):
            actions.append(Action(type="talk_to", target=other.id))
    actions.append(Action(type="do_task"))
    return actions
