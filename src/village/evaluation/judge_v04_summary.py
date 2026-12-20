"""Offline v0.4 model summaries and paired comparisons."""

from village.evaluation.protocol import AXES, STUDENTS, TEACHER

MODELS = (*STUDENTS, TEACHER)
FIELDS = {"model", "event", "seed", "npc", "question_id", "retry_free", *AXES}
Condition = tuple[str, int, str, str]
Index = dict[Condition, dict]


def _index(results: list[dict]) -> dict[str, Index]:
    if not isinstance(results, list):
        raise ValueError("expected a list of results")
    models = {model: {} for model in MODELS}
    for i, row in enumerate(results):
        if (
            not isinstance(row, dict)
            or row.keys() != FIELDS
            or row["model"] not in MODELS
            or type(row["seed"]) is not int
            or type(row["retry_free"]) is not bool
            or any(
                not isinstance(row[k], str) or not row[k].strip()
                for k in ("event", "npc", "question_id")
            )
        ):
            raise ValueError(f"invalid result row {i}")
        for axis in AXES:
            score = row[axis]
            if score is not None and (type(score) is not int or not 1 <= score <= 5):
                raise ValueError(f"invalid {axis} score in row {i}")
        key = row["event"], row["seed"], row["npc"], row["question_id"]
        conditions = models[row["model"]]
        if key in conditions:
            raise ValueError(f"duplicate model and condition in row {i}")
        conditions[key] = row
    return {model: rows for model, rows in models.items() if rows}


def _scores(rows: Index, axis: str) -> dict:
    scores = [row[axis] for row in rows.values() if row[axis] is not None]
    n = len(scores)
    return {
        "n": n,
        "total": len(rows),
        "missing": len(rows) - n,
        "mean": sum(scores) / n if n else None,
    }


def _compare(models: dict[str, Index], left: str, right: str) -> dict:
    a, b = models[left], models[right]
    common = a.keys() & b.keys()
    axes = {}
    for axis in AXES:
        pairs = [
            (a[k][axis], b[k][axis])
            for k in common
            if a[k][axis] is not None and b[k][axis] is not None
        ]
        n = len(pairs)
        deltas = [x - y for x, y in pairs]
        axes[axis] = {
            "n": n,
            "missing": len(common) - n,
            "mean_left": sum(x for x, _ in pairs) / n if n else None,
            "mean_right": sum(y for _, y in pairs) / n if n else None,
            "mean_delta": sum(deltas) / n if n else None,
            "wins": sum(d > 0 for d in deltas),
            "ties": sum(d == 0 for d in deltas),
            "losses": sum(d < 0 for d in deltas),
        }
    return {
        "left": left,
        "right": right,
        "matched_conditions": len(common),
        "axes": axes,
    }


def summarize(results: list[dict]) -> dict:
    """Summarize the supplied slice, leaving retry filtering to the caller.

    Each condition counts once. Paired n counts shared conditions with both
    scores observed on that axis. All paired means and win/tie/loss counts use
    that same subset. Deltas are left minus right, with teacher as reference.
    """
    models = _index(results)
    comparisons = {}
    for model in models:
        if model.endswith("-v1"):
            base = model.removesuffix("-v1") + "-base"
            if base in models:
                comparisons[model] = _compare(models, model, base)
    return {
        "by_model": {
            model: {axis: _scores(rows, axis) for axis in AXES}
            for model, rows in models.items()
        },
        "v1_minus_base": comparisons,
        "student_minus_teacher": {
            model: _compare(models, model, TEACHER)
            for model in STUDENTS
            if model in models and TEACHER in models
        },
    }
