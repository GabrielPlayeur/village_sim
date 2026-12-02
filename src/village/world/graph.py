"""The location graph."""

from collections import deque

from village.models.content import World


class LocationGraph:
    """Undirected graph of locations."""

    def __init__(self, world: World) -> None:
        self._neighbors: dict[str, list[str]] = {loc.id: [] for loc in world.locations}
        for a, b in world.edges:
            self._neighbors[a].append(b)
            self._neighbors[b].append(a)

    def neighbors(self, location: str) -> list[str]:
        """Locations one edge away, in a stable order."""
        return sorted(self._neighbors[location])

    def next_step(self, start: str, goal: str) -> str | None:
        """First location on a shortest path, or None if already there."""
        if start == goal:
            return None
        # Searching from the goal makes the first neighbor of `start` we reach
        # the next step.
        seen, queue = {goal}, deque([goal])
        while queue:
            here = queue.popleft()
            for other in self.neighbors(here):
                if other == start:
                    return here
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        raise ValueError(f"no path from {start} to {goal}")

    def distance(self, start: str, goal: str) -> int:
        """Number of edges on a shortest path."""
        steps = 0
        while (step := self.next_step(start, goal)) is not None:
            start, steps = step, steps + 1
        return steps

    def check_connected(self) -> None:
        """Raise ValueError if some location cannot be reached."""
        first, *others = self._neighbors
        for other in others:
            self.next_step(first, other)
