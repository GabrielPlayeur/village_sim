"""Work leaves traces: what the village notices when someone's job was not done.

Nobody tells an NPC to work. But at the end of each morning and each afternoon, if a person
whose role has a `neglected` text did not spend a single hour on work or craft during that
period (talking with someone at one's own workplace counts: serving is talking too), the
people at their workplace and at the center (where everybody grumbles) notice it: "There
was no fresh bread at the bakery this morning: Bram did not bake." It is a memory like any
other, and so material for talk. A lazy baker can still be lazy; it is
simply seen.
"""

from village.sim.perception import remember
from village.sim.simulation import Simulation

NEGLECT_IMPORTANCE = 5  # worth talking about, not worth an interruption
DUTY_KINDS = ("work", "craft")
DUTY_PERIODS = ("morning", "afternoon")


def count_duty_hour(sim: Simulation) -> None:
    """Called with the hours of the day: an hour of work or craft in this period."""
    period = sim.clock.time_of_day(sim.tick)
    for npc in sim.state.npcs.values():
        task = npc.activity
        working = (
            task is not None and task.type == "task" and task.task_kind in DUTY_KINDS
        )
        serving = npc.id in sim.state.talking and npc.location == npc.role.workplace
        if working or serving:
            done = npc.today.work_by_period
            done[period] = done.get(period, 0) + 1


def notice_neglected_duties(sim: Simulation) -> None:
    """At the first tick after a morning or an afternoon, look back on it."""
    if not sim.settings.duties or sim.tick % sim.clock.period_length:
        return
    period = sim.clock.time_of_day(sim.tick - 1)
    if sim.tick == 0 or period not in DUTY_PERIODS:
        return
    center = sim.state.world.center
    for npc in sim.state.npcs.values():
        role = npc.role
        if role.neglected is None or npc.today.work_by_period.get(period, 0):
            continue
        text = role.neglected.format(name=npc.name, period=period)
        places = {center, role.workplace}
        witnesses = [
            other
            for other in sim.state.npcs.values()
            if other.id != npc.id and other.location in places and not other.is_asleep
        ]
        for other in witnesses:
            remember(sim, other, "observation", text, npc.id, NEGLECT_IMPORTANCE)
        sim.events.emit(
            sim.tick,
            "duty_neglected",
            [npc.id],
            period=period,
            text=text,
            noticed_by=[other.id for other in witnesses],
        )
