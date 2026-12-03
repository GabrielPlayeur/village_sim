"""The progress bar printed while a run is going."""

import time
from collections.abc import Callable
from typing import TextIO

BAR_WIDTH = 30
UP_TWO_AND_CLEAR = "\x1b[2F\x1b[J"


def format_duration(seconds: float) -> str:
    """12s, 3m05s or 1h02m."""
    seconds = max(0, round(seconds))
    if seconds < 60:
        return f"{seconds}s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m{seconds:02d}s"
    return f"{minutes // 60}h{minutes % 60:02d}m"


def format_cost(cost: float) -> str:
    """Dollars, with more digits for small amounts."""
    return f"${cost:.4f}" if cost < 1 else f"${cost:.2f}"


class _Average:
    """Time and cost of the live ticks of one kind (day or night)."""

    def __init__(self) -> None:
        self.ticks = 0
        self.seconds = 0.0
        self.cost = 0.0


class ProgressBar:
    """A bar, then what was spent so far and the estimate on the line below.

    On a terminal the two lines are redrawn in place. Anywhere else (a file, a pipe)
    each tick is written as one plain line.

    A resumed run starts by replaying what is logged, which is instant and free. Only
    the ticks that make new calls count in the estimate: it uses the average live tick,
    separately for night ticks (which reflect) and day ticks, and the ticks to go.
    """

    def __init__(
        self,
        stream: TextIO,
        total: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._stream, self._total, self._clock = stream, total, clock
        self._interactive = stream.isatty()
        self._started = self._tick_started = clock()
        self._live_started: float | None = None
        self._averages = {False: _Average(), True: _Average()}
        self._last_cost = 0.0
        self._drawn = False

    def update(
        self,
        tick: int,
        when: str,
        night: bool,
        live: bool,
        cost: float | None,
        night_ticks_to_go: int,
    ) -> None:
        """Draw the state after `tick`. `live` says whether it made new calls."""
        now = self._clock()
        took, spent = now - self._tick_started, (cost or 0.0) - self._last_cost
        if live and self._live_started is None:
            # Everything before this tick was replayed: it is not part of the pace.
            self._live_started = self._tick_started
        if self._live_started is not None:
            average = self._averages[night]
            average.ticks += 1
            average.seconds += took
            average.cost += spent
        self._tick_started, self._last_cost = now, cost or 0.0
        done = tick + 1
        self._draw(
            bar=self._bar(done, when),
            estimate=self._estimate(
                done, night_ticks_to_go, now, cost, self._live_started is not None
            ),
        )

    def _bar(self, done: int, when: str) -> str:
        filled = BAR_WIDTH * done // self._total
        share = 100 * done // self._total
        bar = "█" * filled + "░" * (BAR_WIDTH - filled)
        return f"{when:<14} [{bar}] {share:>3}%  tick {done}/{self._total}"

    def _estimate(
        self,
        done: int,
        night_to_go: int,
        now: float,
        cost: float | None,
        paced: bool,
    ) -> str:
        elapsed = format_duration(now - self._started)
        so_far = elapsed if cost is None else f"{elapsed} · {format_cost(cost)}"
        if not paced:
            return f"so far {so_far} | replaying the logged ticks"
        to_go = self._total - done
        seconds = money = 0.0
        for night, count in ((True, night_to_go), (False, to_go - night_to_go)):
            average = self._averages[night] if self._averages[night].ticks else None
            average = average or self._pooled()
            seconds += count * average.seconds / average.ticks
            money += count * average.cost / average.ticks
        total_time = format_duration(now - self._started + seconds)
        total = (
            total_time
            if cost is None
            else f"{total_time} · {format_cost(cost + money)}"
        )
        return f"so far {so_far} | estimated {total}"

    def _pooled(self) -> _Average:
        pooled = _Average()
        for average in self._averages.values():
            pooled.ticks += average.ticks
            pooled.seconds += average.seconds
            pooled.cost += average.cost
        return pooled

    def _draw(self, bar: str, estimate: str) -> None:
        if self._interactive:
            if self._drawn:
                self._stream.write(UP_TWO_AND_CLEAR)
            self._stream.write(f"{bar}\n{estimate}\n")
        else:
            self._stream.write(f"{bar} | {estimate}\n")
        self._stream.flush()
        self._drawn = True
