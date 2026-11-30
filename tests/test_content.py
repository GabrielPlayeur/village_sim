"""The shipped characters and scenarios."""

from pathlib import Path

import pytest

from village.config import load_config

SCENARIOS = Path(__file__).parent.parent / "config" / "scenarios"
STORIES = ["no_seed", "rumor", "inspire_party", "conflict"]


def test_shipped_scenarios():
    names = {path.stem for path in SCENARIOS.glob("*.yaml")}
    assert names == {*STORIES, "smoke"}


@pytest.mark.parametrize("name", STORIES)
def test_stories_use_the_whole_cast_for_five_days(name):
    config = load_config(SCENARIOS / f"{name}.yaml")
    assert config.scenario.name == name
    assert config.scenario.days == 5
    assert len(config.characters) == 8
    for card in config.characters:
        assert len(card.relationships) == 7


def test_only_no_seed_has_no_intervention():
    for name in STORIES:
        config = load_config(SCENARIOS / f"{name}.yaml")
        assert bool(config.scenario.interventions) == (name != "no_seed")


def test_a_relationship_with_an_unknown_character_is_rejected(tmp_path):
    root = SCENARIOS.parent
    (tmp_path / "characters").mkdir()
    (tmp_path / "world.yaml").write_text((root / "world.yaml").read_text())
    for path in (root / "characters").glob("*.yaml"):
        text = path.read_text()
        if path.stem == "mara":
            text = text.replace("  tom: {", "  tomm: {")
        (tmp_path / "characters" / path.name).write_text(text)
    with pytest.raises(ValueError, match="tomm"):
        load_config(SCENARIOS / "smoke.yaml", tmp_path)
