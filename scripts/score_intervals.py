"""Bootstrap intervals for the interview scores: how far apart two models really are.

    python scripts/score_intervals.py

Reads evaluation/results/ratings.csv and writes evaluation/results/score_intervals.csv:
the difference of mean scores between two models, with a 95% percentile interval from
5,000 resamples of the valid cases of each model. The cases of one village share their
story, so they are not independent: the intervals are narrower than they should be, and
they leave out the error of the judge itself.
"""

import csv
import random
import statistics
from collections import defaultdict
from pathlib import Path

RESULTS = Path("evaluation/results")
RESAMPLES = 5000
TEACHER = "qwen3.6-35b-a3b"
DIMENSIONS = {  # column, column holding the status of the answer
    "faithfulness": "single_status",
    "character_consistency": "single_status",
    "plausibility": "single_status",
    "temporal_coherence": "pair_status",
}
COMPARISONS = [  # (model, reference)
    ("Qwen3.5-2B-v1", TEACHER),
    ("Qwen3.5-4B-v1", TEACHER),
    ("Qwen3.5-9B-v1", TEACHER),
    ("Qwen3.5-4B-v1", "Qwen3.5-9B-v1"),
    ("Qwen3.5-4B-v1", "Qwen3.5-4B-base"),
]


def load_scores() -> dict[str, dict[str, list[int]]]:
    scores: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    with open(RESULTS / "ratings.csv", newline="") as handle:
        for row in csv.DictReader(handle):
            for dimension, status in DIMENSIONS.items():
                if row[status] == "ok" and row[dimension]:
                    scores[row["model"]][dimension].append(int(row[dimension]))
    return scores


def interval(first: list[int], second: list[int], rng: random.Random) -> tuple[float, float]:
    gaps = sorted(
        statistics.fmean(rng.choices(first, k=len(first)))
        - statistics.fmean(rng.choices(second, k=len(second)))
        for _ in range(RESAMPLES)
    )
    return gaps[int(0.025 * RESAMPLES)], gaps[int(0.975 * RESAMPLES) - 1]


def main() -> None:
    scores = load_scores()
    rng = random.Random(0)
    rows = []
    for model, reference in COMPARISONS:
        for dimension in DIMENSIONS:
            first, second = scores[model][dimension], scores[reference][dimension]
            low, high = interval(first, second, rng)
            gap = statistics.fmean(first) - statistics.fmean(second)
            rows.append([model, reference, dimension, len(first), len(second)]
                        + [f"{value:.3f}" for value in (gap, low, high)])
    with open(RESULTS / "score_intervals.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["model", "reference", "dimension", "n_model", "n_reference",
                         "difference", "low", "high"])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
