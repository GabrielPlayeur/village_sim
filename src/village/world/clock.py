"""Maps ticks to days and times of day."""

from dataclasses import dataclass

PERIODS = ("morning", "afternoon", "evening", "night")


@dataclass(frozen=True)
class Clock:
    """Ticks start at 0 and days at 1. A day starts in the morning and ends at night."""

    ticks_per_day: int

    @property
    def period_length(self) -> int:
        """Ticks in each of the four periods."""
        return self.ticks_per_day // len(PERIODS)

    def day(self, tick: int) -> int:
        """Day number, starting at 1."""
        return tick // self.ticks_per_day + 1

    def time_of_day(self, tick: int) -> str:
        """Period the tick belongs to."""
        return PERIODS[tick % self.ticks_per_day // self.period_length]

    def hour(self, tick: int) -> int:
        """Hour of the day, 0 to 23. The day starts at 6 in the morning."""
        return (6 + tick % self.ticks_per_day * 24 // self.ticks_per_day) % 24

    def is_night(self, tick: int) -> bool:
        """True during the last period of the day."""
        return self.time_of_day(tick) == "night"

    def starts_night(self, tick: int) -> bool:
        """True on the first tick of the night."""
        return tick % self.ticks_per_day == 3 * self.period_length

    def next_dawn(self, tick: int) -> int:
        """First tick of the next day."""
        return self.day(tick) * self.ticks_per_day

    def period_start(self, day: int, period: str) -> int:
        """First tick of a period of a given day."""
        return (day - 1) * self.ticks_per_day + PERIODS.index(
            period
        ) * self.period_length

    def tick_at(self, day: int, hour: int) -> int:
        """The tick of a day and an hour of the day (6 to 23)."""
        return (day - 1) * self.ticks_per_day + (
            hour - 6
        ) % 24 * self.ticks_per_day // 24

    def ticks_until_night(self, tick: int) -> int:
        """Ticks left before the night, or 0 at night."""
        return max(0, 3 * self.period_length - tick % self.ticks_per_day)
