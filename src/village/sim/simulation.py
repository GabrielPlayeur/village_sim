"""The bundle of objects that every step of the tick works on."""

from dataclasses import dataclass, field
from pathlib import Path

from village.agents.controller import Controller
from village.agents.embedding import EmbeddingRelevance
from village.models.content import ResolvedConfig, SimSettings
from village.models.llm_io import Action
from village.recording.event_log import EventLog
from village.world.clock import Clock
from village.world.state import WorldState


@dataclass
class Simulation:
    """A running simulation."""

    config: ResolvedConfig
    state: WorldState
    controller: Controller
    events: EventLog
    run_dir: Path
    embedding: EmbeddingRelevance | None = None  # None: keywords
    # (who, do_task) begun this tick with a thing to examine: see sim/examining.py.
    examinations: list[tuple[str, Action]] = field(default_factory=list)

    @property
    def settings(self) -> SimSettings:
        """Shortcut to the scenario settings."""
        return self.config.scenario.settings

    @property
    def facts(self) -> dict[str, str]:
        """The text of each starting fact, by seed."""
        return {fact.seed_id: fact.text for fact in self.config.scenario.facts}

    @property
    def clock(self) -> Clock:
        """Shortcut to the clock."""
        return self.state.clock

    @property
    def tick(self) -> int:
        """Shortcut to the current tick."""
        return self.state.tick

    @tick.setter
    def tick(self, value: int) -> None:
        self.state.tick = value
