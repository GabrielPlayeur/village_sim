"""Gathering detection and behaviour metrics, on hand-built event logs."""

from collections import Counter

import pytest

from village.models.records import Event
from village.recording.behaviour import (
    entropy,
    npc_metrics,
    task_metrics,
    whisper_metrics,
)
from village.recording.gatherings import find_episodes, gathering_metrics, names_place

NPCS = ("a", "b", "c", "d")
HOMES = {"a": "house_1", "b": "house_2", "c": "farm", "d": "farm"}


class Log:
    """Builds an event log tick by tick."""

    def __init__(self):
        self.events = []
        npcs = {
            npc: {
                "role": "r",
                "workplace": "farm" if npc in "cd" else None,
                "home": HOMES[npc],
                "sociability": 0.5,
                "traits": ["kind", "shy"],
            }
            for npc in NPCS
        }
        places = {
            "tavern": "the Red Cow tavern",
            "farm": "the farm",
            "house_1": "Anna's house",
            "house_2": "Ben's house",
        }
        self.add(
            0,
            "run_started",
            NPCS,
            center="tavern",
            locations=places,
            houses=["house_1", "house_2"],
            npcs=npcs,
        )

    def add(self, tick, type, actors, **payload):
        seq = len(self.events)
        self.events.append(
            Event(seq=seq, tick=tick, type=type, actors=list(actors), payload=payload)
        )

    def days(self, *groups, period="morning"):
        """groups[t] maps a location to who is there at the end of tick t."""
        previous = {}
        for tick in range(len(groups) + 1):
            where = {npc: HOMES[npc] for npc in NPCS} | previous
            # Events at tick t+1 show the positions at the end of tick t.
            self.add(tick, "tick_started", NPCS, time_of_day=period, positions=where)
            if tick < len(groups):
                previous = {
                    npc: place
                    for place, people in groups[tick].items()
                    for npc in people
                }
        self.events.sort(key=lambda event: event.tick)

    def say(self, tick, speaker, listener, text, seeds=(), heard=(), **fields):
        self.add(
            tick,
            "utterance",
            [speaker, listener],
            text=text,
            call_id=f"call_{tick}",
            conversation_id=f"conv_{tick}",
            seed_ids=list(seeds),
            overheard_by=list(heard),
            **fields,
        )

    def plan(self, npc, location, start, end, intention=None):
        slot = {
            "location": location,
            "start_tick": start,
            "end_tick": end,
            "intention_id": intention and intention["id"],
        }
        intentions = [intention] if intention else []
        self.add(0, "reflect", [npc], plan=[slot], intentions=intentions)

    def move(self, tick, npc, location, seeds=(), exposed=(), outcome="executed"):
        self.add(
            tick,
            "action",
            [npc],
            outcome=outcome,
            executed={"type": "go_to", "location": location},
            seed_ids=list(seeds),
            exposed_seed_ids=list(exposed),
        )


TOGETHER = {"tavern": "abc"}
APART = {}


def _origin(log):
    metrics = gathering_metrics(log.events)
    return [detail["origin"] for detail in metrics["details"]]


def test_a_planned_meeting_is_a_gathering():
    log = Log()
    log.say(1, "a", "b", "Meet me at the tavern tonight!")
    log.days(APART, APART, APART, TOGETHER, TOGETHER, APART)
    metrics = gathering_metrics(log.events)
    assert metrics["count"] == 1
    (found,) = metrics["details"]
    assert found["location"] == "tavern"
    assert (found["start_tick"], found["end_tick"]) == (3, 4)
    assert found["attendees"] == ["a", "b", "c"]
    assert found["with_evidence"] == ["a", "b"]
    assert found["lines"] == ["call_1"]
    assert found["origin"] == "emergent"


def test_co_presence_alone_is_not_a_gathering():
    log = Log()
    log.days(APART, TOGETHER, TOGETHER)
    metrics = gathering_metrics(log.events)
    assert metrics["count"] == 0
    assert metrics["co_presence_episodes"] == metrics["without_evidence"] == 1


@pytest.mark.parametrize(
    "groups",
    [
        [APART, TOGETHER, APART, TOGETHER],  # never twice in a row
        [APART, {"tavern": "ab"}, {"tavern": "ab"}],  # only two
        [APART, {"tavern": "abc"}, {"tavern": "abd"}],  # not the same three
    ],
)
def test_too_short_or_too_small(groups):
    log = Log()
    log.say(0, "a", "b", "See you at the tavern.")
    log.days(*groups)
    assert find_episodes(log.events) == []


def test_people_may_come_and_go_during_a_gathering():
    log = Log()
    log.say(0, "a", "b", "See you at the tavern.")
    log.days(APART, {"tavern": "abc"}, {"tavern": "abcd"}, {"tavern": "abd"})
    (found,) = gathering_metrics(log.events)["details"]
    assert found["attendees"] == ["a", "b", "c", "d"]
    assert (found["start_tick"], found["end_tick"]) == (1, 3)


def test_someone_who_only_passes_by_does_not_attend():
    log = Log()
    log.say(0, "a", "b", "See you at the tavern.")
    log.days(APART, TOGETHER, {"tavern": "abcd"}, TOGETHER)
    (found,) = gathering_metrics(log.events)["details"]
    assert found["attendees"] == ["a", "b", "c"]


def test_an_episode_does_not_continue_the_next_day():
    log = Log()
    log.days(TOGETHER, TOGETHER, TOGETHER)
    for event in log.events:
        if event.type == "tick_started" and event.tick == 1:
            event.payload["time_of_day"] = "night"
    assert find_episodes(log.events) == []


def test_exposure_of_the_inviting_conversation_counts():
    log = Log()
    log.say(0, "a", "b", "See you at the tavern.")
    log.add(
        0,
        "conversation_started",
        ["a", "b"],
        conversation_id="conv_0",
        exposed_seed_ids=["s"],
    )
    log.days(APART, TOGETHER, TOGETHER)
    assert _origin(log) == ["exposed"]


def test_the_night_breaks_episodes():
    log = Log()
    log.days(TOGETHER, TOGETHER, period="night")
    assert find_episodes(log.events) == []


def test_the_workplace_of_the_majority_does_not_count():
    log = Log()
    log.say(0, "c", "a", "Come to the farm.", heard="d")
    log.days(APART, {"farm": "acd"}, {"farm": "acd"})
    metrics = gathering_metrics(log.events)
    assert metrics["count"] == 0 and metrics["at_work"] == 1


def test_half_of_the_people_at_work_is_not_a_majority():
    log = Log()
    log.say(0, "c", "a", "Come to the farm.")
    log.days(APART, {"farm": "abcd"}, {"farm": "abcd"})
    assert gathering_metrics(log.events)["count"] == 1


def test_evidence_must_concern_two_attendees():
    log = Log()
    log.say(0, "a", "d", "I will be at the tavern.")
    log.days(APART, TOGETHER, TOGETHER)  # d does not come
    assert gathering_metrics(log.events)["count"] == 0


def test_overhearing_an_invitation_counts():
    log = Log()
    log.say(0, "d", "a", "The tavern, at noon.", heard="bc")
    log.days(APART, TOGETHER, TOGETHER)
    (found,) = gathering_metrics(log.events)["details"]
    assert found["with_evidence"] == ["a", "b", "c"]


@pytest.mark.parametrize(
    "tick, counts", [(5, False), (6, True), (29, True), (30, False)]
)
def test_only_lines_of_the_previous_day_count(tick, counts):
    log = Log()
    log.say(tick, "a", "b", "See you at the tavern.")
    log.days(*[APART] * 30, TOGETHER, TOGETHER)  # starts at tick 30
    assert gathering_metrics(log.events)["count"] == counts


def test_plan_slots_are_evidence_and_bring_their_seeds():
    intention = {"id": "i", "seed_ids": ["seed_1"], "exposed_seed_ids": []}
    log = Log()
    log.plan("a", "tavern", 2, 6, intention)
    log.plan("b", "tavern", 3, 4)
    log.days(APART, APART, TOGETHER, TOGETHER)
    (found,) = gathering_metrics(log.events)["details"]
    assert found["plan_slots"] == 2
    assert (found["origin"], found["seed_ids"]) == ("seeded", ["seed_1"])


def test_plans_for_another_time_or_place_are_no_evidence():
    log = Log()
    log.plan("a", "tavern", 4, 6)
    log.plan("b", "farm", 1, 4)
    log.plan("a", "tavern", 0, 1)
    log.plan("c", "tavern", 0, 1)
    log.days(APART, TOGETHER, TOGETHER, APART)
    assert gathering_metrics(log.events)["count"] == 0


def test_origin_of_a_gathering():
    def log(line_seeds=(), **move):
        log = Log()
        log.say(0, "a", "b", "See you at the tavern.", seeds=line_seeds)
        log.move(1, "c", "tavern", **move)
        log.days(APART, TOGETHER, TOGETHER)
        return log

    assert _origin(log()) == ["emergent"]
    assert _origin(log(line_seeds=["s"])) == ["seeded"]
    assert _origin(log(seeds=["s"])) == ["seeded"]
    assert _origin(log(exposed=["s"])) == ["exposed"]
    assert _origin(log(seeds=["s"], outcome="conflict")) == ["emergent"]


def test_only_the_last_move_brought_someone_there():
    log = Log()
    log.say(0, "a", "b", "See you at the tavern.")
    log.move(0, "c", "tavern", seeds=["s"])
    log.move(1, "c", "tavern")
    log.days(APART, TOGETHER, TOGETHER)
    assert _origin(log) == ["emergent"]


@pytest.mark.parametrize(
    "text, place, name, pronoun, expected",
    [
        ("Meet at the Tavern!", "tavern", "the Red Cow tavern", None, True),
        ("The Red Cow tavern it is", "tavern", "the Red Cow tavern", None, True),
        ("I saw a red cow", "tavern", "the Red Cow tavern", None, False),
        ("the taverns of the town", "tavern", "the Red Cow tavern", None, False),
        ("at the guard post", "guard_post", "the guard post", None, True),
        ("Come to Anna's house", "house_1", "Anna's house", None, True),
        ("Ask Anna", "house_1", "Anna's house", None, False),
        ("Come to my house", "house_1", "Anna's house", "my", True),
        ("I will come to your place", "house_1", "Anna's house", "your", True),
        ("Come to my house", "house_1", "Anna's house", None, False),
    ],
)
def test_names_place(text, place, name, pronoun, expected):
    assert names_place(text, place, name, pronoun) is expected


def test_my_house_is_the_house_of_the_speaker():
    for speaker, listener, text, count in (
        ("a", "b", "Come to my house.", 1),
        ("b", "a", "Come to my house.", 0),  # this is house_2
        ("b", "a", "I will come to your house.", 1),
    ):
        log = Log()
        log.say(0, speaker, listener, text)
        log.days(APART, {"house_1": "abc"}, {"house_1": "abc"})
        assert gathering_metrics(log.events)["count"] == count


def _task(log, tick, npc, text, kind, chosen=True):
    activity = {"type": "task", "task": text, "task_kind": kind, "is_chosen": chosen}
    log.add(tick, "activity_started", [npc], activity=activity)


def test_task_metrics():
    log = Log()
    _task(log, 0, "a", "Baking bread", "work")
    log.add(2, "activity_ended", ["a"], activity={})
    _task(log, 2, "a", "baking bread ", "work")  # the same task
    _task(log, 3, "a", "singing", "expression")
    _task(log, 0, "b", "resting", "rest", chosen=False)
    log.days(*[APART] * 3)  # four waking ticks
    metrics = task_metrics(log.events)
    assert metrics["started"] == 3
    assert metrics["by_kind"] == {"work": 2, "expression": 1}
    assert metrics["per_npc"]["a"]["distinct"] == 2
    assert metrics["per_npc"]["a"]["work_share"] == 0.75
    assert metrics["work_share"] == round(3 / 16, 3)
    assert metrics["per_npc"]["b"] == {
        "distinct": 0,
        "kind_entropy": None,
        "work_share": 0.0,
    }


def test_work_still_running_at_the_end_of_the_log_counts():
    log = Log()
    _task(log, 1, "a", "plowing", "work")
    log.days(APART)
    assert task_metrics(log.events)["per_npc"]["a"]["work_share"] == 0.5


def test_entropy():
    assert entropy(Counter()) is None
    assert entropy(Counter(work=5)) == 0
    assert entropy(Counter(work=2, rest=2)) == 1


def test_npc_metrics():
    log = Log()
    log.add(1, "conversation_started", ["a", "b"], conversation_id="c")
    log.say(1, "a", "b", "x", whisper=True)
    log.say(2, "a", "b", "y", whisper=False)
    # a passes through the tavern at tick 0, then stays during ticks 2 and 3.
    log.days({"tavern": "a"}, APART, {"tavern": "a"}, {"tavern": "a"})
    metrics = npc_metrics(log.events)
    assert metrics["a"] == {
        "role": "r",
        "workplace": None,
        "home": "house_1",
        "sociability": 0.5,
        "traits": ["kind", "shy"],
        "conversations_initiated": 1,
        "lines_said": 2,
        "whisper_rate": 0.5,
        "center_share": 0.75,
        "center_share_without_passages": 0.5,
    }
    assert metrics["b"]["conversations_initiated"] == 0
    assert metrics["b"]["whisper_rate"] is None


def test_whisper_metrics():
    log = Log()
    line = {"mentions_rumor": None, "whisper": True}
    log.say(1, "a", "b", "x", **line, noticed_by=["c", "d"])
    log.say(2, "a", "b", "x", **(line | {"mentions_rumor": "r"}), noticed_by=[])
    log.say(3, "a", "b", "x", **(line | {"whisper": False}), noticed_by=[])
    assert whisper_metrics(log.events) == {
        "count": 2,
        "share_of_lines": 0.667,
        "rumor_share": 0.5,
        "mean_observers": 1.0,
        "unnoticed": 1,
    }
