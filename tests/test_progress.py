"""The progress bar and its estimates."""

import io

from village.recording.progress import ProgressBar, format_cost, format_duration


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_durations_and_costs_are_short():
    assert [format_duration(s) for s in (4.4, 65, 3725)] == ["4s", "1m05s", "1h02m"]
    assert (format_cost(0.01234), format_cost(12.3456)) == ("$0.0123", "$12.35")


def test_one_line_per_tick_when_not_a_terminal():
    stream, clock = io.StringIO(), Clock()
    bar = ProgressBar(stream, total=4, clock=clock)
    for tick in range(2):
        clock.now += 10
        bar.update(tick, "day 1 morning", False, True, 0.5 * (tick + 1), 0)
    first, second = stream.getvalue().splitlines()
    assert "tick 1/4" in first and "25%" in first
    assert "so far 10s · $0.5000 | estimated 40s · $2.00" in first
    assert "tick 2/4" in second
    # two ticks to go at 10 s and $0.5 each
    assert "so far 20s · $1.00 | estimated 40s · $2.00" in second


def test_night_ticks_are_estimated_apart():
    stream, clock = io.StringIO(), Clock()
    bar = ProgressBar(stream, total=4, clock=clock)
    clock.now += 10
    bar.update(0, "day 1 morning", False, True, 1.0, 1)
    clock.now += 30
    bar.update(1, "day 1 night", True, True, 4.0, 0)
    clock.now += 10
    bar.update(2, "day 2 morning", False, True, 5.0, 1)
    # one night to go: 30 s and $3, as the first night did
    assert "estimated 1m20s · $8.00" in stream.getvalue().splitlines()[-1]


def test_replayed_ticks_do_not_set_the_pace():
    stream, clock = io.StringIO(), Clock()
    bar = ProgressBar(stream, total=4, clock=clock)
    bar.update(0, "day 1 morning", False, False, 2.0, 0)
    assert "replaying" in stream.getvalue()
    clock.now += 10
    bar.update(1, "day 1 noon", False, True, 3.0, 0)
    # the replayed tick's $2 is not counted: $1 per live tick, two to go
    assert "estimated 30s · $5.00" in stream.getvalue().splitlines()[-1]


def test_no_cost_when_the_backend_has_none():
    stream, clock = io.StringIO(), Clock()
    bar = ProgressBar(stream, total=2, clock=clock)
    clock.now += 5
    bar.update(0, "day 1 morning", False, True, None, 0)
    line = stream.getvalue()
    assert "$" not in line and "estimated 10s" in line


def test_terminal_redraws_the_two_lines_in_place():
    stream, clock = Terminal(), Clock()
    bar = ProgressBar(stream, total=2, clock=clock)
    bar.update(0, "day 1 morning", False, True, 0.1, 0)
    assert "\x1b[" not in stream.getvalue()
    bar.update(1, "day 1 noon", False, True, 0.2, 0)
    assert stream.getvalue().count("\x1b[2F") == 1
    assert stream.getvalue().count("\n") == 4
