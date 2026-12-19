"""Build model-blind samples, an audit index and matched pairs offline."""

import csv
import hashlib
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from village.evaluation.interviews import read_interview
from village.models.llm_io import InterviewOutput
from village.recording.run_dir import load_run_dir

Row = dict[str, Any]


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _digest(data: Any) -> str:
    return hashlib.sha256(_json(data).encode()).hexdigest()


def _rows(run: Path, questions: Path, events: dict[str, str]):
    config, options = load_run_dir(run)
    scenario = config.scenario
    # The same event name must describe the same cast, world and initial facts.
    definition = config.model_dump(exclude={"scenario": {"seed", "settings"}})
    digest = _digest(definition)
    if events.setdefault(scenario.name, digest) != digest:
        raise ValueError(f"different event definitions for {scenario.name}")

    # Compare settings across seeds without exporting endpoints or the full card.
    settings = _digest(
        [scenario.settings.model_dump(), options.extra_body, options.json_mode]
    )
    for answer, call, slot in read_interview(run, questions, config, options):
        messages = [m.model_dump() for m in call.messages]
        sample_id = _digest([run.name, call.call_id])
        sample = {
            "sample_id": sample_id,
            "messages": messages,
            "response": (
                InterviewOutput.model_validate(call.parsed_output).model_dump()
                if call.valid
                else None
            ),
        }
        meta = {
            **answer.model_dump(exclude={"answer", "emotion"}),
            "sample_id": sample_id,
            "run_id": run.name,
            "event": scenario.name,
            "lore": scenario.lore,
            "seed": scenario.seed,
            "slot": slot,
            "tick": call.tick,
            "model": call.model,
            "served_model": call.served_model or call.model,
            "prompt_style": call.prompt_style,
            "temperature": call.temperature,
            "settings_sha256": settings,
            "prompt_sha256": _digest(messages),
            "retry_count": call.retry_count,
            "errors": call.errors,
            "raw_output": call.raw_output,
            "visible_memory_ids": [m["id"] for m in call.context["memories"]],
        }
        yield sample, meta


def _pair(kind: str, left: Row, right: Row) -> Row:
    return {
        "kind": kind,
        "left_id": left["sample_id"],
        "right_id": right["sample_id"],
        "same_prompt": left["prompt_sha256"] == right["prompt_sha256"],
        "both_valid": left["valid"] and right["valid"],
        "retry_free": left["retry_count"] == right["retry_count"] == 0,
    }


def _pairs(rows: list[Row]):
    """Pair by experimental condition, never by line or directory order."""
    index = {}
    starts = defaultdict(list)
    for row in rows:
        model, phase = row["model"], row["phase"]
        key = (row["event"], row["npc"], row["question_id"])
        cell = (model, row["seed"], phase, key)
        if cell in index:
            raise ValueError(f"duplicate experimental condition: {cell}")
        index[cell] = row
        if phase == "start":
            starts[model, row["served_model"], row["settings_sha256"], key].append(row)

    for (model, seed, phase, key), row in index.items():
        if phase == "start":
            yield _pair("start_end", row, index[model, seed, "end", key])
        if model.endswith("-base"):
            tuned = model.removesuffix("-base") + "-v1"
            other = index.get((tuned, seed, phase, key))
            if other and other["settings_sha256"] == row["settings_sha256"]:
                yield _pair("base_v1", row, other)

    for group in starts.values():
        for left, right in combinations(sorted(group, key=lambda r: r["seed"]), 2):
            if left["prompt_sha256"] == right["prompt_sha256"]:
                yield _pair("start_start", left, right)


def _counts(rows: list[Row]) -> Row:
    return {
        "answers": len(rows),
        "valid": sum(r["valid"] for r in rows),
        "retried": sum(r["retry_count"] > 0 for r in rows),
        "with_visible_memories": sum(bool(r["visible_memory_ids"]) for r in rows),
        "with_kept_citations": sum(bool(r["because_memory_ids"]) for r in rows),
        "answers_with_unknown_ids": sum(bool(r["dropped"]) for r in rows),
        "unknown_ids": sum(r["dropped"].get("unknown_memory", 0) for r in rows),
    }


def _group_counts(rows: list[Row], field: str) -> Row:
    groups = defaultdict(list)
    for row in rows:
        groups[row[field]].append(row)
    return {key: _counts(group) for key, group in groups.items()}


def _write_pairs(path: Path, rows: list[Row]) -> Row:
    counts = {}
    with path.open("w", encoding="utf-8", newline="") as file:
        fields = [
            "kind",
            "left_id",
            "right_id",
            "same_prompt",
            "both_valid",
            "retry_free",
        ]
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for pair in _pairs(rows):
            group = counts.setdefault(
                pair["kind"], {"total": 0, "same_prompt": 0, "retry_free_valid": 0}
            )
            group["total"] += 1
            group["same_prompt"] += pair["same_prompt"]
            group["retry_free_valid"] += pair["both_valid"] and pair["retry_free"]
            writer.writerow(pair)
    return counts


def _export(runs: list[Path], questions: Path, folder: Path) -> Row:
    rows = []
    events = {}
    with (
        (folder / "samples.jsonl").open("w", encoding="utf-8", newline="\n") as samples,
        (folder / "metadata.jsonl").open(
            "w", encoding="utf-8", newline="\n"
        ) as metadata,
    ):
        for run in sorted(runs):
            try:
                for sample, meta in _rows(run, questions, events):
                    samples.write(_json(sample) + "\n")
                    metadata.write(_json(meta) + "\n")
                    rows.append(meta)
            except (KeyError, ValueError, OSError) as error:
                raise ValueError(f"{run.name}: {error}") from error
    return {
        "schema_version": 1,
        "question_set": questions.stem,
        "event_sha256": events,
        "questions_sha256": hashlib.sha256(questions.read_bytes()).hexdigest(),
        "runs": len(runs),
        "total": _counts(rows),
        "by_phase": _group_counts(rows, "phase"),
        "by_model": _group_counts(rows, "model"),
        "by_event": _group_counts(rows, "event"),
        "by_prompt_style": _group_counts(rows, "prompt_style"),
        "by_question": _group_counts(rows, "question_id"),
        "by_run": _group_counts(rows, "run_id"),
        "pairs": _write_pairs(folder / "pairs.csv", rows),
    }


def build(runs: list[Path], questions: Path, out: Path) -> Row:
    """Stage the full export so validation failures leave earlier results intact."""
    if not runs:
        raise ValueError("no evaluation runs found")
    if len({run.name for run in runs}) != len(runs):
        raise ValueError("duplicate run IDs")
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as temp:
        folder = Path(temp)
        stats = _export(runs, questions, folder)
        stats["sha256"] = {}
        for path in sorted(folder.iterdir()):
            with path.open("rb") as file:
                stats["sha256"][path.name] = hashlib.file_digest(
                    file, "sha256"
                ).hexdigest()
        text = json.dumps(stats, indent=2, sort_keys=True, ensure_ascii=False)
        (folder / "stats.json").write_text(text + "\n", "utf-8", newline="\n")
        for name in [*stats["sha256"], "stats.json"]:
            (folder / name).replace(out / name)
    return stats
