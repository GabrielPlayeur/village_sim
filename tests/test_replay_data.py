"""What the graphic replay reads from run folders: the run list and the villagers."""

from pathlib import Path

import pytest
from replay_run import make_run

VIEWER = Path(__file__).parent.parent / "src" / "village" / "visual_replay"


@pytest.fixture(autouse=True)
def viewer_on_path(monkeypatch):
    monkeypatch.syspath_prepend(str(VIEWER))


@pytest.fixture
def history(tmp_path):
    from npc_data import RunHistory

    return RunHistory(make_run(tmp_path / "run"))


def ids(memories):
    return [m.id for m in memories]


def test_profile_has_name_age_and_job(history):
    profile = history.profile("eustace")

    assert (profile.name, profile.age, profile.role) == ("Eustace Fletcher", 43, "guard")


def test_profile_has_the_context_of_the_card(history):
    profile = history.profile("eustace")

    assert profile.backstory.startswith("A soldier's son")
    assert profile.routine.startswith("Walks the road")
    assert profile.goals == ("Find the thief.", "Earn a captain's rank.")
    assert profile.secret == "He once took a bribe."


def test_a_card_without_context_gives_an_empty_profile(history):
    profile = history.profile("hamon")

    assert (profile.backstory, profile.routine, profile.goals, profile.secret) == ("", "", (), "")


def test_relations_are_those_of_the_moment_best_first(history):
    before = [("Berenice Ravenscroft", 3), ("Hamon Fairchild", -2)]
    after = [("Berenice Ravenscroft", 3), ("Hamon Fairchild", -4)]

    assert history.relations("eustace", 4) == before
    assert history.relations("eustace", 5) == after
    assert history.relations("eustace", 0) == before  # going back


def test_memories_are_only_those_already_formed(history):
    assert "m3" not in ids(history.memories("eustace", 4))
    assert "m3" in ids(history.memories("eustace", 5))


def test_memories_are_ranked_by_importance_and_freshness(history):
    assert ids(history.memories("eustace", 5)) == ["m3", "m1", "m2"]
    assert ids(history.memories("eustace", 5, count=1)) == ["m3"]


def test_a_refreshed_memory_is_not_listed_twice(history):
    assert sorted(ids(history.memories("eustace", 7))) == ["m1", "m2", "m3"]


def test_a_villager_without_memories_has_an_empty_list(history):
    assert history.memories("hamon", 7) == []


def test_history_survives_missing_files(tmp_path):
    from npc_data import RunHistory

    history = RunHistory(make_run(tmp_path / "run", config=False, start=False))
    profile = history.profile("eustace")

    assert (profile.name, profile.age, profile.role) == ("Eustace", None, "guard")
    assert history.relations("eustace", 0) == []


def test_run_information(tmp_path):
    from run_data import read_run

    run = read_run(make_run(tmp_path / "20261203-233133_festival_2_deepseek_2"))

    assert run.scenario == "festival_2"
    assert run.model == "deepseek-v4.1-flash"
    assert run.date == "03/12 23:31"
    assert run.situation == "The festival begins on day 3."
    assert (run.days, run.seed, run.ticks_run) == (4, 2, 96)
    assert run.villagers[0] == ("Eustace Fletcher", "guard")
    assert run.status == "finished"
    assert run.calls == {"decide": 5, "speak": 7}


def test_a_run_in_progress_is_unfinished(tmp_path):
    from run_data import read_run

    run = read_run(make_run(tmp_path / "run", summary=False))

    assert run.status == "unfinished"
    assert run.scenario == "festival_2"


def test_a_broken_file_does_not_hide_the_run(tmp_path):
    from run_data import read_run

    folder = make_run(tmp_path / "my_run")
    (folder / "config.json").write_text("{not json", encoding="utf-8")
    (folder / "summary.json").write_text("[]", encoding="utf-8")

    run = read_run(folder)

    assert run.scenario == "my_run"
    assert run.villagers == []


def test_runs_are_found_in_every_folder_newest_first(tmp_path):
    from run_data import find_runs

    old = make_run(tmp_path / "runs" / "20261201-100000_a")
    new = make_run(tmp_path / "eval" / "model" / "20261204-100000_b")

    runs = find_runs([tmp_path / "runs", tmp_path / "eval", tmp_path / "absent"])

    assert [r.path for r in runs] == [new, old]


def test_pilot_runs_are_not_listed(tmp_path):
    from run_data import find_runs

    kept = make_run(tmp_path / "runs" / "20261204-100000_server")
    make_run(tmp_path / "runs" / "pilot" / "20261203-100000_trial")
    flagged = make_run(tmp_path / "runs" / "20261205-100000_flagged")
    (flagged / "run.json").write_text('{"pilot": true}', encoding="utf-8")

    assert [r.path for r in find_runs([tmp_path / "runs"])] == [kept]


def test_a_run_of_an_older_engine_still_opens(tmp_path):
    """Old runs have memory kinds and settings the engine no longer knows."""
    from npc_data import RunHistory

    folder = make_run(tmp_path / "run")
    events = folder / "events.jsonl"
    events.write_text(events.read_text().replace('"heard"', '"rumor"'))
    config = folder / "config.json"
    old = '"settings": {"retrieval": {"top_k": 3, "gone_since": 1}}'
    config.write_text(config.read_text().replace('"settings": {}', old))

    assert ids(RunHistory(folder).memories("eustace", 5)) == ["m3", "m1", "m2"]
