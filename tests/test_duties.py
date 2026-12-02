"""Work leaves traces: a morning without work is noticed."""

from conftest import events_of, run_ticks, work

NO_BREAD = "There was no fresh bread at the bakery this morning: Bram did not bake."


def _morning(sim, bram_works: bool) -> None:
    """Bram either bakes for an hour or idles all morning; Mara stays at the tavern."""
    sim.controller.actions["bram"] = [
        work(1, text="baking bread") if bram_works else work(6, kind="leisure"),
        work(6, kind="leisure"),
    ]
    run_ticks(sim, 7)  # the morning is ticks 0 to 5


def _contents(sim, npc):
    return [m.content for m in sim.state.npcs[npc].memories.entries]


def test_a_morning_without_work_is_noticed_at_the_workplace_and_the_center(sim):
    sim.state.npcs["mara"].location = "tavern"
    sim.state.npcs["pip"].location = "bakery"
    sim.state.npcs["edda"].location = "farm"
    _morning(sim, bram_works=False)
    assert NO_BREAD in _contents(sim, "mara")  # at the center
    assert NO_BREAD in _contents(sim, "pip")  # at the bakery
    assert NO_BREAD not in _contents(sim, "edda")  # far away
    assert NO_BREAD not in _contents(sim, "bram")
    (event,) = [e for e in events_of(sim, "duty_neglected") if e.actors == ["bram"]]
    assert (event.tick, event.payload["period"]) == (6, "morning")
    assert set(event.payload["noticed_by"]) >= {"mara", "pip"}


def test_one_hour_of_work_is_enough(sim):
    _morning(sim, bram_works=True)
    assert not [e for e in events_of(sim, "duty_neglected") if e.actors == ["bram"]]


def test_villagers_have_no_duty(sim):
    _morning(sim, bram_works=False)
    neglected = {e.actors[0] for e in events_of(sim, "duty_neglected")}
    assert "bram" in neglected and not neglected & {"tom", "greta", "finn"}


def test_duties_can_be_turned_off(sim):
    sim.settings.duties = False
    _morning(sim, bram_works=False)
    assert events_of(sim, "duty_neglected") == []


def test_talking_at_ones_own_workplace_counts_as_work(sim):
    from conftest import talk

    sim.state.npcs["tom"].location = "bakery"
    sim.state.npcs["bram"].location = "bakery"
    sim.controller.actions["tom"] = [talk("bram"), work(6, kind="leisure")]
    sim.controller.actions["bram"] = [work(6, kind="leisure")]
    run_ticks(sim, 7)
    assert not [e for e in events_of(sim, "duty_neglected") if e.actors == ["bram"]]
