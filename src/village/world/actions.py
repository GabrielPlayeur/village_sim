"""The action catalogue: what is legal, and what each action does.

To add an action: extend `ActionType`, then `_CHECKS`, `legal_actions` and `execute`.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from village.models.llm_io import Action
from village.world.graph import LocationGraph
from village.world.state import NpcState, WorldState

MIN_DURATION = 1
MAX_DURATION = 8


@dataclass
class Effect:
    """What an executed action looks like, from inside and outside."""

    own_memory: str
    witnessed: list[tuple[str, str]] = field(default_factory=list)  # (location, text)


def check(
    state: WorldState, graph: LocationGraph, npc: NpcState, action: Action
) -> str | None:
    """Return None if the action is legal right now, else a short reason code."""
    return _CHECKS[action.type](state, graph, npc, action)


def _check_continue(
    state: WorldState, graph: LocationGraph, npc: NpcState, action: Action
) -> str | None:
    # Finished activities are cleared, so having one means being interrupted.
    return None if npc.activity is not None else "nothing_to_continue"


def _check_go_to(
    state: WorldState, graph: LocationGraph, npc: NpcState, action: Action
) -> str | None:
    if action.location is None:
        return "missing_location"
    if not graph.are_adjacent(npc.location, action.location):
        return "not_adjacent"
    return None


def _check_target(state: WorldState, npc: NpcState, action: Action) -> str | None:
    if action.target is None:
        return "missing_target"
    if action.target == npc.id:
        return "target_is_self"
    if action.target not in state.npcs:
        return "unknown_target"
    if state.npcs[action.target].location != npc.location:
        return "target_not_here"
    return None


def _check_talk_to(
    state: WorldState, graph: LocationGraph, npc: NpcState, action: Action
) -> str | None:
    return _check_target(state, npc, action)


def _check_give_item(
    state: WorldState, graph: LocationGraph, npc: NpcState, action: Action
) -> str | None:
    if action.item is None:
        return "missing_item"
    if action.item not in npc.inventory:
        return "item_not_owned"
    return _check_target(state, npc, action)


def _check_duration(
    state: WorldState, graph: LocationGraph, npc: NpcState, action: Action
) -> str | None:
    if action.duration is None:
        return "missing_duration"
    if not MIN_DURATION <= action.duration <= MAX_DURATION:
        return "bad_duration"
    return None


def _check_work(
    state: WorldState, graph: LocationGraph, npc: NpcState, action: Action
) -> str | None:
    if npc.location != npc.card.workplace:
        return "not_at_workplace"
    return _check_duration(state, graph, npc, action)


_Check = Callable[[WorldState, LocationGraph, NpcState, Action], str | None]

_CHECKS: dict[str, _Check] = {
    "continue": _check_continue,
    "go_to": _check_go_to,
    "talk_to": _check_talk_to,
    "work": _check_work,
    "give_item": _check_give_item,
    "rest": _check_duration,
}


def legal_actions(
    state: WorldState, graph: LocationGraph, npc: NpcState
) -> list[Action]:
    """All legal actions, as templates (durations are left for the NPC to choose)."""
    others = [other.id for other in state.at(npc.location, exclude=(npc.id,))]
    actions = [Action(type="continue")] if npc.activity is not None else []
    actions += [Action(type="go_to", location=x) for x in graph.neighbors(npc.location)]
    actions += [Action(type="talk_to", target=other) for other in others]
    if npc.location == npc.card.workplace:
        actions.append(Action(type="work"))
    actions += [
        Action(type="give_item", item=item, target=other)
        for item in npc.inventory
        for other in others
    ]
    actions.append(Action(type="rest"))
    return actions


def execute(state: WorldState, npc: NpcState, action: Action) -> Effect:
    """Apply an already validated action to the world.

    `continue` changes nothing, and conversations are run later by the engine.
    """
    here = npc.location
    if action.type == "go_to":
        npc.location = action.location
        origin, destination = (
            state.location_name(here),
            state.location_name(npc.location),
        )
        return Effect(
            f"I went from {origin} to {destination}.",
            [
                (here, f"{npc.name} left for {destination}."),
                (npc.location, f"{npc.name} arrived from {origin}."),
            ],
        )
    if action.type == "give_item":
        target = state.npcs[action.target]
        npc.inventory.remove(action.item)
        target.inventory.append(action.item)
        item = state.item_name(action.item)
        text = f"{npc.name} gave {item} to {target.name}."
        return Effect(f"I gave {item} to {target.name}.", [(here, text)])
    if action.type == "work":
        task = npc.card.work_description
        return Effect(
            f"I started to work: {task}.", [(here, f"{npc.name} is at work: {task}.")]
        )
    if action.type == "talk_to":
        return Effect(f"I went to talk to {state.npcs[action.target].name}.")
    if action.type == "rest":
        return Effect(f"I rested at {state.location_name(here)}.")
    return Effect("I kept on with what I was doing.")
