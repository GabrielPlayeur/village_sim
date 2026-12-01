"""Load the questions and the states of the village they are asked in."""

from pathlib import Path

from village.agents.embedding import load_relevance
from village.agents.retrieval import keyword_overlap
from village.library import read_yaml, require, unique
from village.models.content import ResolvedConfig
from village.models.interview import Phase, Question
from village.models.records import Snapshot
from village.world.state import WorldState, restored_state


def load_questions(path: Path, config: ResolvedConfig) -> list[Question]:
    """Questions with names and character ids instead of slots."""
    questions = [Question.model_validate(item) for item in read_yaml(path) or []]
    if not questions:
        raise ValueError(f"{path}: no question")
    unique("question", [question.id for question in questions])
    people = {r.slot: r.character for r in config.village.residents}
    names = {card.id: card.name for card in config.characters}
    by_slot = {slot: names[npc] for slot, npc in people.items()}
    for question in questions:
        label = f"question {question.id}"
        try:
            question.text = question.text.format_map(by_slot)
        except KeyError as error:
            raise ValueError(f"{label}: unknown slot {error}") from error
        if question.about is not None:
            require(label, [question.about], people)
            question.about = people[question.about]
    return questions


def load_states(run_dir: Path, config: ResolvedConfig) -> dict[Phase, WorldState]:
    """The village before the first tick, and after the last one."""
    events = run_dir / "events.jsonl"
    if '"type":"run_ended"' not in events.read_text(encoding="utf-8"):
        raise ValueError(f"{run_dir} is not a finished run")
    folder = run_dir / "snapshots"
    paths: dict[Phase, Path] = {
        "start": folder / "start.json",
        "end": max(folder.glob("tick_*.json")),
    }
    relevance = load_relevance(config.scenario.settings.retrieval) or keyword_overlap
    return {
        phase: restored_state(
            config,
            Snapshot.model_validate_json(path.read_text(encoding="utf-8")),
            relevance,
        )
        for phase, path in paths.items()
    }
