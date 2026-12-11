"""The run as the replay tells it: moments, steps, poses, thoughts and day ends. No pygame."""

from pathlib import Path

import pytest
from replay_run import make_run

VIEWER = Path(__file__).parent.parent / "src" / "village" / "visual_replay"


@pytest.fixture(autouse=True)
def viewer_on_path(monkeypatch):
    monkeypatch.syspath_prepend(str(VIEWER))


@pytest.fixture
def story(tmp_path):
    from story import Story

    return Story(make_run(tmp_path / "run"))


def by_tick(story):
    return {m.tick: m for m in story.moments}


@pytest.mark.parametrize(
    "tick, tpd, hour", [(0, 24, 6), (18, 24, 0), (23, 24, 5), (25, 24, 7), (10, 48, 11)]
)
def test_hour_of(tick, tpd, hour):
    from story import hour_of

    assert hour_of(tick, tpd) == hour


def test_conversations_play_one_after_the_other(story):
    kinds = [
        (s.kind, s.conversation, s.line)
        for s in story.steps
        if story.moments[s.moment].tick == 2
    ]
    assert kinds == [("tick", None, None), ("line", 0, 0), ("line", 0, 1), ("line", 1, 0)]


def test_a_speech_is_a_conversation_of_its_own(story):
    speech = story.moments[1].conversations[1]
    assert speech.lines[0].kind == "speech" and speech.lines[0].target is None


def test_skip_target_is_the_last_line(story):
    first_line = story.first_step(1) + 1
    assert story.conversation_end(first_line) == first_line + 1
    assert story.moments[1].conversations[0].summary == "Eustace warned Berenice about the rain."


def test_skip_target_outside_a_conversation_is_the_step_itself(story):
    assert story.conversation_end(0) == 0


def test_a_pose_lasts_until_the_activity_ends(story):
    moments = by_tick(story)
    assert moments[2].poses["hamon"] == "work"
    assert moments[3].poses["hamon"] == "work"
    assert moments[5].poses["hamon"] == "sleep"


def test_markers(story):
    m = by_tick(story)[2]
    assert m.markers["eustace"] == "talk" and m.markers["hamon"] == "work"


def test_a_neglected_duty_marks_the_villager(story):
    assert by_tick(story)[5].markers["eustace"] == "duty"


def test_the_thought_and_the_refusal(story):
    a = by_tick(story)[2].actions["hamon"]
    assert a.verb == "wiping the tables" and a.thought == "The tables are sticky."
    assert a.refused == "Wanted to talk to Gosha, but nobody by that name was around."
    assert by_tick(story)[3].actions["hamon"] == a  # carried with the pose


def test_sleep_without_an_action(story):
    a = by_tick(story)[5].actions["hamon"]
    assert a.verb == "sleeping" and a.thought == "Asleep for the night."


def test_go_to_reads_as_words(story):
    assert by_tick(story)[2].actions["eustace"].verb == "going to the bakery"


def test_recap_step_on_reflect(story):
    from story import Change

    recaps = [s for s in story.steps if s.kind == "recap"]
    assert len(recaps) == 2 and story.moments[recaps[0].moment].tick == 5
    assert story.recap_of(recaps[0]) == (
        "eustace",
        [Change("eustace", "hamon", -2, -4, "He hides something.")],
    )
    assert story.recap_of(recaps[1])[0] == "berenice"


def test_the_starting_facts(story):
    assert story.facts == ["The common coin is kept at the tavern."]


def test_banners(story):
    moments = by_tick(story)
    assert moments[3].banners == ["The festival begins."]
    assert moments[5].banners == ["Nobody kept watch on the road."]


def test_actions_of_the_day_newest_first(story):
    assert [a.verb for a in story.actions_of("hamon", 3)] == ["wiping the tables"]


def test_names_and_hours(story):
    assert story.names["eustace"] == "Eustace Fletcher"
    assert by_tick(story)[2].hour == 8 and by_tick(story)[2].day == 1


def test_an_unlisted_reason_reads_as_words():
    from story import refusal

    assert (
        refusal("talk to Gosha", "brand_new_reason")
        == "Wanted to talk to Gosha, but brand new reason."
    )


def _append(run, *events):
    import json

    with open(run / "events.jsonl", "a") as f:
        for i, (tick, kind, actors, payload) in enumerate(events):
            line = dict(seq=1000 + i, tick=tick, type=kind, actors=actors, payload=payload)
            f.write(json.dumps(line) + "\n")


def test_villagers_stand_where_the_tick_leaves_them(tmp_path):
    """The engine moves a villager during the tick, before its conversations: the
    moment shows them where they went, not where they were when it began."""
    from replay_run import action, tick_started
    from story import Story

    run = make_run(tmp_path / "run")
    _append(
        run,
        tick_started(8),
        action(8, "berenice", "Ale!", {"type": "go_to", "location": "tavern"}),
        tick_started(9, berenice="tavern"),
    )
    moments = by_tick(Story(run))
    assert moments[8].targets["berenice"] == "tavern"


def test_a_move_on_the_last_tick_still_shows(tmp_path):
    from replay_run import action, tick_started
    from story import Story

    run = make_run(tmp_path / "run")
    _append(
        run,
        tick_started(8),
        action(8, "berenice", "Ale!", {"type": "go_to", "location": "tavern"}),
    )
    assert by_tick(Story(run))[8].targets["berenice"] == "tavern"


def test_going_to_someone_names_them_and_where_they_really_are(tmp_path):
    """The model may think Hamon is at the farm; the engine takes Berenice to him."""
    from replay_run import tick_started
    from story import Story

    run = make_run(tmp_path / "run")
    move = {"type": "go_to", "target": "hamon", "location": None, "task": None, "task_kind": None}
    payload = {
        "requested": move,
        "executed": {**move, "location": "tavern"},
        "outcome": "executed",
        "reason": None,
        "thought": "Hamon is at the farm.",
    }
    _append(run, tick_started(8), (8, "action", ["berenice"], payload))
    verb = by_tick(Story(run))[8].actions["berenice"].verb
    assert verb == "going to the Copper Kettle tavern to find Hamon Fairchild"


def test_a_refused_visit_names_the_person(tmp_path):
    from replay_run import tick_started
    from story import Story

    run = make_run(tmp_path / "run")
    move = {"type": "go_to", "target": "hamon", "location": None, "task": None, "task_kind": None}
    payload = {"requested": move, "executed": None, "outcome": "illegal",
               "reason": "already_here", "thought": "Hamon is at the farm."}
    _append(run, tick_started(8), (8, "action", ["berenice"], payload))
    refused = Story(run).actions_of("berenice", 8)[0].refused
    assert refused.startswith("Wanted to go and find Hamon Fairchild")
