"""Shared helpers: a small simulation, and a controller that follows a script."""

import asyncio
from pathlib import Path

import pytest

from village.agents.controller import Decision, Finding, Reflection, Speech, Summary
from village.config import load_config
from village.models.llm_io import (
    Action,
    NarrateOutput,
    ReflectOutput,
    SpeakOutput,
    SummarizeOutput,
)
from village.models.options import BudgetLimits, ModelChoice, RunOptions
from village.recording.event_log import EventLog
from village.run import TASKS
from village.sim.engine import run_tick
from village.sim.simulation import Simulation
from village.world.state import initial_state

CONFIG = Path(__file__).parent.parent / "config"
TEST_EVENT = Path(__file__).parent / "event.yaml"


def mock_options(**limits) -> RunOptions:
    """Every task answered by the mock."""
    mock = ModelChoice(backend="mock", model="mock", base_url=None)
    return RunOptions(
        tasks=dict.fromkeys(TASKS, mock),
        json_mode="schema",
        extra_body=None,
        max_retries=0,
        limits=BudgetLimits(**limits),
    )


class ScriptedController:
    """Plays queued actions and lines; otherwise NPCs doze and end conversations."""

    def __init__(self) -> None:
        self.actions: dict[str, list[Action]] = {}
        self.lines: list[SpeakOutput] = []
        self.decide_calls = []
        self.speak_calls = []
        self.reflect_calls = []
        self.summarize_calls = []
        self.summaries: list[str] = []  # "" makes an invalid-looking empty summary
        self.narrate_calls = []
        self.findings: list[str] = []  # what close looks show, in order
        self.reflections: dict[str, ReflectOutput] = {}  # used every night
        self.reflections_valid = True
        self.valid = True  # of decisions

    async def decide(self, contexts, attempt=1, invited=False):
        decisions = []
        for context in contexts:
            self.decide_calls.append(context)
            queue = self.actions.get(context.card.id, [])
            action = queue.pop(0) if queue else work(8, kind="rest", text="dozing")
            decisions.append(
                Decision(action, "test", f"d{len(self.decide_calls)}", self.valid)
            )
        return decisions

    async def speak(self, contexts):
        speeches = []
        for context in contexts:
            self.speak_calls.append(context)
            line = self.lines.pop(0) if self.lines else say("Bye.", end=True)
            speeches.append(Speech(line, f"s{len(self.speak_calls)}", True))
        return speeches

    async def summarize(self, contexts):
        results = []
        for context in contexts:
            self.summarize_calls.append(context)
            text = (
                self.summaries.pop(0)
                if self.summaries
                else f"{len(context.lines)} lines."
            )
            results.append(
                Summary(
                    SummarizeOutput(summary=text), f"m{len(self.summarize_calls)}", True
                )
            )
        return results

    async def narrate(self, contexts):
        results = []
        for context in contexts:
            self.narrate_calls.append(context)
            text = self.findings.pop(0) if self.findings else ""
            call_id = f"n{len(self.narrate_calls)}"
            results.append(Finding(NarrateOutput(finding=text), call_id, True))
        return results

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


def say(
    text: str, end: bool = False, whisper: bool = False, **mentions: str
) -> SpeakOutput:
    return SpeakOutput(
        utterance=text,
        emotion="neutral",
        whisper=whisper,
        end_conversation=end,
        **mentions,
    )


def work(
    duration: int = 1, kind="work", text: str = "sweeping the floor", **fields
) -> Action:
    """A valid task."""
    return Action(
        type="do_task", task=text, task_kind=kind, duration=duration, **fields
    )


def talk(target: str, topic: str = "the weather", **fields) -> Action:
    return Action(type="talk_to", target=target, topic=topic, **fields)


def contents(npc) -> list[str]:
    """What an NPC remembers, as text."""
    return [memory.content for memory in npc.memories.entries]


def run_ticks(sim: Simulation, count: int) -> None:
    """Advance the simulation by some ticks."""
    for _ in range(count):
        asyncio.run(run_tick(sim))
        sim.tick += 1


def events_of(sim: Simulation, type: str):
    return [event for event in sim.events.events if event.type == type]


@pytest.fixture
def config():
    """The test event, without its starting situation."""
    loaded = load_config(TEST_EVENT)
    loaded.scenario.situation = ""
    loaded.scenario.facts = []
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
