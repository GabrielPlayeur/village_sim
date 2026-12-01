"""Who knows which rumor, in which version, from whom and since when."""

from village.models.memory import Rumor, RumorVersion, Via


class RumorBook:
    """All rumors of a run. The engine's private record: NPCs never see it."""

    def __init__(self) -> None:
        self.rumors: dict[str, Rumor] = {}
        self._versions: dict[tuple[str, str], RumorVersion] = {}

    def create(self, seed_id: str, text: str, target: str, tick: int) -> Rumor:
        """Register a new rumor whispered by the god."""
        rumor = Rumor(
            id=f"rumor_{len(self.rumors) + 1}",
            seed_id=seed_id,
            original_text=text,
            created_tick=tick,
            first_target=target,
        )
        self.rumors[rumor.id] = rumor
        return rumor

    def learn(
        self, rumor_id: str, npc: str, text: str, source: str, tick: int, via: Via
    ) -> RumorVersion | None:
        """Record what the NPC heard, or return None if it already knew the rumor.

        Keeping only the first version gives each NPC a single "learned from" edge,
        so the spread of a rumor is a tree.
        """
        if (rumor_id, npc) in self._versions:
            return None
        version = RumorVersion(
            rumor_id=rumor_id,
            holder=npc,
            text=text,
            learned_from=source,
            via=via,
            tick=tick,
        )
        self._versions[rumor_id, npc] = version
        return version

    def known_by(self, npc: str) -> list[RumorVersion]:
        """Every rumor the NPC knows, as it heard it."""
        return [v for v in self._versions.values() if v.holder == npc]
