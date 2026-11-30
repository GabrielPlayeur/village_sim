"""The bundle of objects that every step of the tick works on."""

from dataclasses import dataclass
from pathlib import Path

from village.agents.controller import Controller
from village.models.content import ResolvedConfig, SimSettings
from village.recording.event_log import EventLog
from village.world.clock import Clock
from village.world.graph import LocationGraph
from village.world.state import WorldState


@dataclass
class Simulation:
    """A running simulation."""

    config: ResolvedConfig
    state: WorldState
    graph: LocationGraph
    clock: Clock
    controller: Controller
    events: EventLog
    run_dir: Path
    tick: int = 0

    @property
    def settings(self) -> SimSettings:
        """Shortcut to the scenario settings."""
        return self.config.scenario.settings
