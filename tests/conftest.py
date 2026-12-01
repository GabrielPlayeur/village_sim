"""Shared helpers: a small simulation, and a controller that follows a script."""

import asyncio
from pathlib import Path

import pytest

from village.agents.controller import Decision, Reflection, Speech
from village.config import load_config
from village.models.llm_io import Action, ReflectOutput, SpeakOutput
from village.recording.event_log import EventLog
from village.sim.engine import run_tick
from village.sim.simulation import Simulation
from village.world.state import initial_state

CONFIG = Path(__file__).parent.parent / "config"
SMOKE = CONFIG / "scenarios" / "smoke.yaml"
TEST_VILLAGE = Path(__file__).parent / "village.yaml"


class ScriptedController:
    """Plays queued actions and lines; otherwise NPCs rest and end conversations."""

    def __init__(self) -> None:
        self.actions: dict[str, list[Action]] = {}
        self.lines: list[SpeakOutput] = []
        self.decide_calls = []
        self.speak_calls = []
        self.reflect_calls = []
        self.reflections: dict[str, ReflectOutput] = {}  # used every night
        self.reflections_valid = True

    async def decide(self, contexts):
        decisions = []
        for context in contexts:
            self.decide_calls.append(context)
            queue = self.actions.get(context.card.id, [])
            action = queue.pop(0) if queue else Action(type="rest", duration=8)
            decisions.append(
                Decision(action, "test", f"d{len(self.decide_calls)}", True)
            )
        return decisions

    async def speak(self, contexts):
        speeches = []
        for context in contexts:
            self.speak_calls.append(context)
            line = self.lines.pop(0) if self.lines else say("Bye.", end=True)
            speeches.append(Speech(line, f"s{len(self.speak_calls)}", True))
        return speeches

    async def reflect(self, contexts):
        empty = ReflectOutput(opinions=[], intentions=[], plan=[])
        results = []
        for context in contexts:
            self.reflect_calls.append(context)
            output = self.reflections.get(context.card.id, empty)
            call_id = f"r{len(self.reflect_calls)}"
            results.append(
                Reflection(
                    output.model_copy(deep=True), call_id, self.reflections_valid
                )
            )
        return results

    def who_decided(self, tick: int) -> list[str]:
        return [c.card.id for c in self.decide_calls if c.clock.tick == tick]


def say(text: str, end: bool = False, **mentions: str) -> SpeakOutput:
    return SpeakOutput(
        utterance=text, emotion="neutral", end_conversation=end, **mentions
    )


def run_ticks(sim: Simulation, count: int) -> None:
    """Advance the simulation by some ticks."""
    for _ in range(count):
        asyncio.run(run_tick(sim))
        sim.tick += 1


def events_of(sim: Simulation, type: str):
    return [event for event in sim.events.events if event.type == type]


@pytest.fixture
def config():
    """The smoke scenario in the test village, without its god seeds."""
    loaded = load_config(SMOKE, TEST_VILLAGE)
    loaded.scenario.interventions = []
    return loaded


@pytest.fixture
def sim(config, tmp_path):
    (tmp_path / "snapshots").mkdir()
    simulation = Simulation(
        config=config,
        state=initial_state(config),
        controller=ScriptedController(),
        events=EventLog(tmp_path),
        run_dir=tmp_path,
    )
    yield simulation
    simulation.events.close()
