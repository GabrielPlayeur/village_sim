"""Close looks at things: the narrator decides once what a thing shows."""

from conftest import contents, events_of, run_ticks, work

from village.agents.prompts import render
from village.models.content import Fact
from village.sim.examining import thing_key


def _read_ledger(sim, npc="mara", thing="Tom's ledger"):
    sim.controller.actions[npc] = [
        work(2, text="reading the ledger aloud", examine=thing)
    ]


def _at_tavern(sim, *npcs):
    for npc in npcs:
        sim.state.npcs[npc].location = "tavern"


def test_what_is_found_is_known_by_all_present_and_stays_true(sim):
    sim.config.scenario.facts = [
        Fact(text="Tom sells stolen wool.", known_by=["tom"], seed_id="seed_1")
    ]
    _at_tavern(sim, "mara", "tom", "greta")
    _read_ledger(sim)
    sim.controller.findings = ["In Tom's hand: stolen wool he sells at night."]
    run_ticks(sim, 1)
    (context,) = sim.controller.narrate_calls
    assert context.thing == "Tom's ledger" and context.examiner.id == "mara"
    assert context.facts == ["Tom sells stolen wool."]  # the truth, secrets included
    assert contents(sim.state.npcs["mara"])[-1] == (
        "I examined Tom's ledger: In Tom's hand: stolen wool he sells at night."
    )
    greta = sim.state.npcs["greta"].memories.entries[-1]
    assert greta.content == (
        "Mara examined Tom's ledger: In Tom's hand: stolen wool he sells at night."
    )
    assert greta.seed_ids == ["seed_1"]  # it speaks of the fact
    # A truth seen with one's own eyes: it does not fade, and is not "own action" (half).
    assert greta.kind == sim.state.npcs["mara"].memories.entries[-1].kind == "finding"
    assert greta.importance < sim.settings.interrupt_importance
    (event,) = events_of(sim, "examined")
    assert event.payload["call_id"] == "n1"
    assert set(event.actors) == {"mara", "tom", "greta"}
    assert sim.state.findings == {
        "tom's ledger": "In Tom's hand: stolen wool he sells at night."
    }


def test_a_second_look_shows_the_same_without_asking(sim):
    _at_tavern(sim, "mara", "tom")
    _read_ledger(sim)
    sim.controller.findings = ["A torn page."]
    run_ticks(sim, 1)
    _read_ledger(sim, "tom", "the Tom's Ledger.")
    sim.state.npcs["tom"].activity = None
    run_ticks(sim, 1)
    assert len(sim.controller.narrate_calls) == 1
    assert contents(sim.state.npcs["tom"])[-1] == (
        "I examined the Tom's Ledger.: A torn page."
    )


def test_nothing_clear_is_not_kept_and_not_told(sim):
    _at_tavern(sim, "mara", "tom")
    _read_ledger(sim)
    sim.controller.findings = [""]  # a failed call
    run_ticks(sim, 1)
    assert sim.state.findings == {}
    assert contents(sim.state.npcs["mara"])[-1] == (
        "I examined Tom's ledger: nothing clear."
    )
    assert not any("examined" in c for c in contents(sim.state.npcs["tom"]))
    assert sim.state.npcs["mara"].memories.entries[-1].kind == "own_action"


def test_the_narrator_sees_truths_not_memories(sim):
    _at_tavern(sim, "mara", "tom")
    sim.state.findings = {"sack": "Salt, not silver."}
    _read_ledger(sim)
    run_ticks(sim, 1)
    (context,) = sim.controller.narrate_calls
    system, user = (m.content for m in render("narrate", context, "full"))
    assert "Earlier findings:\n- sack: Salt, not silver." in user
    assert "Mara is reading the ledger aloud." in user
    assert "memor" not in user.lower()


def test_a_thing_is_the_same_however_it_is_written():
    assert thing_key("The Ledger.") == thing_key("the ledger") == "ledger"
    assert thing_key("Tom's sack!") == "tom's sack"
