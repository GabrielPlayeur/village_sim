"""The event builder: random characters, their relationships and the lore."""

import importlib.util

import pytest
import yaml
from conftest import CONFIG

from village.building.build import build_event, pick_lore, twin_event
from village.building.characters import draw_traits, slug
from village.building.relationships import STRONG, strong_link_count
from village.config import load_config
from village.library import load_library
from village.models.event import TODO
from village.models.rules import RoleRule

SEEDS = range(30)


@pytest.fixture
def library():
    return load_library(CONFIG)


def _script():
    path = CONFIG.parent / "scripts" / "build_village.py"
    spec = importlib.util.spec_from_file_location("build_village", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _by_role(event, role):
    return [c.id for c in event.characters if c.role == role]


def _card(event, npc):
    return next(c for c in event.characters if c.id == npc)


def test_one_new_character_per_slot(library):
    for seed in SEEDS:
        event = build_event(library, seed)
        assert [c.slot for c in event.characters] == list(library.slots)
        for character in event.characters:
            role = library.slots[character.slot]
            assert character.role == role.id
            assert (character.house is None) == (role.sleeps_at == "workplace")
            low, high = library.generation.roles[role.id].ages
            assert low <= character.age <= high
            assert character.id == slug(character.name.split()[0])
        assert len({c.name.split()[-1] for c in event.characters}) == 8
        houses = [c.house for c in event.characters if c.house]
        assert houses == ["house_1", "house_2", "house_3"]


def test_same_seed_same_event(library):
    assert build_event(library, 3) == build_event(library, 3)
    assert build_event(library, 3) != build_event(library, 4)


def test_traits_never_contradict_each_other(library):
    import random

    clashes = {frozenset(pair) for pair in library.generation.incompatible_traits}
    for seed in range(300):
        traits = draw_traits(library, random.Random(seed), "villager")
        assert "jovial host" not in traits
        assert 2 <= len(traits) <= 3 and len(set(traits)) == len(traits)
        assert not any(
            frozenset((a, b)) in clashes for a in traits for b in traits if a != b
        )


def test_what_only_a_writer_can_invent_is_left_todo(library):
    event = build_event(library, 1, lore_id="spy")
    for character in event.characters:
        assert character.backstory == TODO and character.goals == [TODO]
        assert character.knowledge_limits != TODO
        assert TODO not in character.speech_style
    styles = [c.speech_style for c in event.characters if c.speech_style]
    assert len(set(styles)) == len(styles)  # no particular manner twice
    spy = next(c for c in event.characters if c.slot == "villager_2")
    assert spy.secret == TODO  # the lore asks for it
    assert spy.name.split()[0] in event.brief
    assert "{" not in event.brief + event.situation


def test_only_strong_feelings_need_a_story(library):
    story = library.rules.story_from
    for seed in SEEDS:
        for row in build_event(library, seed).relationships.values():
            for relationship in row.values():
                is_todo = relationship.note.startswith(f"{TODO} (hint: ")
                assert is_todo == (abs(relationship.affinity) >= story)


def test_lores_fill_slots_with_names_and_ids(library):
    event = build_event(library, 2, lore_id="rumor")
    guard, keeper = _by_role(event, "guard")[0], _by_role(event, "tavern_keeper")[0]
    (fact,) = event.facts
    assert fact.known_by == [keeper]
    assert fact.text.startswith(_card(event, guard).name)
    assert event.id == "rumor_2" and event.lore == "rumor"


def test_lores_are_drawn_within_the_split(library):
    held_out = set(library.splits.held_out_lores)
    drawn = {pick_lore(library, seed, "train", None).id for seed in range(200)}
    assert not drawn & held_out and "smoke" not in drawn
    assert len(drawn) > 5
    assert {pick_lore(library, seed, "test", None).id for seed in SEEDS} == held_out
    with pytest.raises(ValueError, match="not in the train split"):
        pick_lore(library, 1, "train", "missing_coin")
    with pytest.raises(ValueError, match="unknown lore"):
        pick_lore(library, 1, "train", "atlantis")


def test_a_batch_of_seeds_goes_through_every_lore(library):
    drawable = {lore.id for lore in library.lores if lore.drawn} - set(
        library.splits.held_out_lores
    )
    n = len(drawable)
    for start in (0, n, 5 * n):
        batch = [
            pick_lore(library, seed, "train", None).id
            for seed in range(start, start + n)
        ]
        assert sorted(batch) == sorted(drawable)


def test_the_same_seed_gives_the_same_people_in_any_lore(library):
    a = build_event(library, 4, lore_id="festival")
    b = build_event(library, 4, lore_id="potion")
    assert a.relationships == b.relationships
    for x, y in zip(a.characters, b.characters):
        assert x.model_dump(exclude={"secret"}) == y.model_dump(exclude={"secret"})


def test_a_twin_keeps_who_people_are_and_rewrites_what_they_want(library):
    source = build_event(library, 4, lore_id="festival")
    for character in source.characters:  # as if a model had written them
        character.backstory, character.goals = f"Story of {character.id}.", ["Dance."]
        if character.secret:
            character.secret = "Old secret."
    twin = twin_event(library, source, "potion")
    assert (twin.id, twin.lore, twin.twin_of) == (
        "potion_4_twin",
        "potion",
        "festival_4",
    )
    assert twin.relationships == source.relationships
    assert "{" not in twin.situation and twin.situation != source.situation
    for old, new in zip(source.characters, twin.characters):
        assert new.backstory == old.backstory and new.traits == old.traits
        assert new.goals == [TODO]
        expected = TODO if new.slot == "villager_3" else old.secret
        assert new.secret == expected
    with pytest.raises(ValueError, match="already uses"):
        twin_event(library, source, "festival")


def test_baker_and_apprentice_are_always_strongly_linked(library):
    for seed in SEEDS:
        event = build_event(library, seed)
        (baker,) = _by_role(event, "baker")
        (apprentice,) = _by_role(event, "apprentice")
        for a, b in ((baker, apprentice), (apprentice, baker)):
            assert abs(event.relationships[a][b].affinity) >= STRONG


def test_strong_links_follow_sociability(library):
    for seed in SEEDS:
        event = build_event(library, seed)
        for npc, row in event.relationships.items():
            strong = sum(abs(r.affinity) >= STRONG for r in row.values())
            assert strong == strong_link_count(_card(event, npc), 8, library.rules)


@pytest.mark.parametrize(
    "sociability, expected", [(0, 1), (0.1, 1), (0.125, 2), (0.5, 3), (1, 5)]
)
def test_strong_link_count(library, sociability, expected):
    card = build_event(library, 1).characters[5]
    card = card.model_copy(update={"sociability": sociability})
    assert strong_link_count(card, 8, library.rules) == expected
    assert strong_link_count(card, 2, library.rules) == 1


def test_the_tavern_keeper_knows_everyone_mildly(library):
    for seed in SEEDS:
        event = build_event(library, seed)
        (keeper,) = _by_role(event, "tavern_keeper")
        row = event.relationships[keeper]
        assert all(relationship.affinity for relationship in row.values())
        assert all(event.relationships[npc][keeper].affinity for npc in row)
        assert sum(abs(r.affinity) >= STRONG for r in row.values()) <= 3


def test_strong_feelings_are_never_met_with_indifference(library):
    event = build_event(library, 5)
    for a, row in event.relationships.items():
        for b, relationship in row.items():
            if abs(relationship.affinity) >= STRONG:
                back = event.relationships[b][a].affinity
                assert back != 0
                if abs(back) < STRONG:
                    assert (back > 0) == (relationship.affinity > 0)


def test_a_new_role_rule_needs_no_code(library):
    library.rules.roles.append(RoleRule(role="farmer", knows_everyone=True))
    event = build_event(library, 1)
    (farmer,) = _by_role(event, "farmer")
    assert all(r.affinity for r in event.relationships[farmer].values())


def test_the_script_writes_drafts_that_mock_runs_accept(tmp_path, capsys):
    _script().main(["--seed", "9", "--count", "3", "--out-dir", str(tmp_path)])
    paths = sorted(tmp_path.glob("*.yaml"))
    assert len(paths) == 3
    for path in paths:
        with pytest.raises(ValueError, match="draft"):
            load_config(path, CONFIG)
        config = load_config(path, CONFIG, allow_draft=True)
        assert config.village.split == "train"
    data = yaml.safe_load(paths[0].read_text())
    assert list(data["characters"][0])[:3] == ["id", "slot", "name"]
    with pytest.raises(SystemExit, match="exists"):
        _script().main(["--seed", "9", "--out-dir", str(tmp_path)])
    _script().main(["--seed", "4", "--split", "test", "--out-dir", str(tmp_path)])
    assert load_config(tmp_path / "missing_coin_4.yaml", CONFIG, allow_draft=True)


def test_check_tells_drafts_from_finished_events(tmp_path, capsys):
    _script().main(["--seed", "9", "--lore", "festival", "--out-dir", str(tmp_path)])
    draft = tmp_path / "festival_9.yaml"
    with pytest.raises(SystemExit) as failed:
        _script().main(["--check", str(draft)])
    assert failed.value.code == 1
    assert "TODO left: characters[0]." in capsys.readouterr().out
    finished = (
        draft.read_text().replace("TODO (hint: ", "(").replace("TODO", "Written.")
    )
    draft.write_text(finished)
    assert load_config(draft, CONFIG).scenario.name == "festival_9"
    with pytest.raises(SystemExit) as passed:
        _script().main(["--check", str(draft)])
    assert passed.value.code == 0
    assert "ready" in capsys.readouterr().out


def test_the_backstory_prompt_holds_the_instructions_and_the_file(tmp_path):
    path = CONFIG.parent / "scripts" / "backstory_prompt.py"
    spec = importlib.util.spec_from_file_location("backstory_prompt", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _script().main(["--seed", "2", "--out-dir", str(tmp_path)])
    (draft,) = tmp_path.glob("*.yaml")
    text = module.prompt(draft.read_text())
    assert "Replace each of them" in text
    assert text.count("```") == 2 and "relationships:" in text
