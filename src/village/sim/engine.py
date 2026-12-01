"""The tick loop."""

import json
from pathlib import Path
from typing import Any

from village.agents.controller import LLMController
from village.agents.embedding import load_relevance
from village.agents.retrieval import keyword_overlap
from village.errors import RunStopped
from village.llm.budget import Budget
from village.llm.caller import LLMCaller
from village.llm.client import LLMClient
from village.models.content import ResolvedConfig
from village.recording.call_log import CallLog
from village.recording.event_log import EventLog, write_affinity, write_snapshot
from village.recording.resume import KnownLogs
from village.recording.summary import build_summary
from village.sim.activities import finish_due_activities
from village.sim.conversation import run_conversations
from village.sim.deciding import decide_step
from village.sim.night import run_night_tick
from village.sim.simulation import Simulation
from village.sim.situation import give_facts
from village.sim.triggers import collect
from village.world.state import WorldState, initial_state


async def run_simulation(
    config: ResolvedConfig,
    clients: dict[str, LLMClient],
    run_dir: Path,
    budget: Budget | None = None,
    known: KnownLogs | None = None,
) -> dict:
    """Run a whole scenario, write all logs into run_dir and return the summary.

    `known` holds the logs of an interrupted run to resume.
    """
    settings, seed = config.scenario.settings, config.scenario.seed
    budget, known = budget or Budget(), known or KnownLogs()
    embedding = load_relevance(settings.retrieval)
    events, calls = EventLog(run_dir, known.events), CallLog(run_dir, known.calls)
    sim = Simulation(
        config=config,
        state=initial_state(config, embedding or keyword_overlap),
        controller=LLMController(LLMCaller(clients, calls, budget), settings, seed),
        events=events,
        run_dir=run_dir,
        embedding=embedding,
    )
    try:
        await run_ticks(sim)
    except RunStopped as stop:
        why = type(stop).__name__
        events.emit(sim.tick, "run_stopped", [], why=why, detail=str(stop))
        raise
    finally:
        # Written even after a crash, so a partial run can still be analysed.
        events.close()
        calls.close()
        summary = build_summary(events.events, calls.records)
        summary["usage"] = budget.report()
        (run_dir / "summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
    return summary


async def run_ticks(sim: Simulation) -> None:
    """Advance through every tick of the scenario."""
    scenario = sim.config.scenario
    total = scenario.days * scenario.settings.ticks_per_day
    sim.events.emit(
        0,
        "run_started",
        list(sim.state.npcs),
        scenario=scenario.name,
        seed=scenario.seed,
        ticks=total,
        **_setting(sim.state),
    )
    write_affinity(sim.run_dir, sim.state, day=0)
    give_facts(sim)
    write_snapshot(sim.run_dir, sim.state, "start")
    for tick in range(total):
        sim.tick = tick
        await run_tick(sim)
        if tick % scenario.settings.snapshot_every == 0 or tick == total - 1:
            write_snapshot(sim.run_dir, sim.state)
    sim.events.emit(sim.tick, "run_ended", list(sim.state.npcs), ticks=total)


async def run_tick(sim: Simulation) -> None:
    """One tick. Consequences of this tick trigger decisions at the next one."""
    finish_due_activities(sim)
    _emit_tick_started(sim)
    if sim.clock.is_night(sim.tick):
        await run_night_tick(sim)
        return
    triggers = collect(sim)
    meetings = await decide_step(sim, triggers)
    await run_conversations(sim, meetings)


def _setting(state: WorldState) -> dict[str, Any]:
    """What metrics need to know about people and places, so that events are enough."""
    return {
        "center": state.world.center,
        "locations": {loc.id: loc.name for loc in state.world.locations},
        "houses": [loc.id for loc in state.world.locations if loc.is_house],
        "npcs": {
            npc.id: {
                "role": npc.role.id,
                "workplace": npc.role.workplace,
                "home": npc.home,
                "sociability": npc.card.sociability,
                "traits": npc.card.traits,
            }
            for npc in state.npcs.values()
        },
    }


def _emit_tick_started(sim: Simulation) -> None:
    npcs = sim.state.npcs.values()
    sim.events.emit(
        sim.tick,
        "tick_started",
        [npc.id for npc in npcs],
        day=sim.clock.day(sim.tick),
        time_of_day=sim.clock.time_of_day(sim.tick),
        positions={npc.id: npc.location for npc in npcs},
        activities={npc.id: npc.activity and npc.activity.model_dump() for npc in npcs},
    )
