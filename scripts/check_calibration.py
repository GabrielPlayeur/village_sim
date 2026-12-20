"""Verify the strict human calibration from the released confusion matrices."""

import argparse
import csv
from math import isclose
from pathlib import Path
from statistics import fmean


RESULTS = Path(__file__).resolve().parents[1] / "evaluation/results"
DIMENSIONS = (
    "faithfulness",
    "character_consistency",
    "plausibility",
    "temporal_coherence",
)
SCORES = range(1, 6)
CASES, STRICT = 48, 45


def read_table(path, keys, columns, required):
    """Require one row per key and the exact released columns."""
    with path.open(encoding="utf-8", newline="") as src:
        reader = csv.reader(src, strict=True)
        header = [*keys, *columns]
        if next(reader, None) != header:
            raise ValueError(f"{path.name} has an unexpected header")
        rows = {}
        for row in reader:
            key = tuple(row[: len(keys)])
            if len(row) != len(header) or key in rows or key not in required:
                raise ValueError(f"{path.name} has an invalid or duplicate row {key}")
            rows[key] = row[len(keys) :]
        if rows.keys() != required:
            raise ValueError(f"{path.name} is missing rows {required - rows.keys()}")
    return rows


def metrics(rows, dimension):
    """Use human scores as rows and judge scores as columns."""
    pairs = []
    for human in SCORES:
        for judge, count in enumerate(rows[dimension, str(human)], start=1):
            if not count.isdecimal() or int(count) > STRICT:
                raise ValueError(f"invalid confusion count for {dimension}")
            pairs.extend([(human, judge)] * int(count))
    n = len(pairs)
    if n != STRICT:
        raise ValueError(f"confusion total for {dimension} is {n}, expected {STRICT}")
    humans, judges = zip(*pairs)
    delta = [j - h for h, j in pairs]
    gaps = list(map(abs, delta))
    # Linear kappa compares observed gaps with all independent pairings.
    expected = sum(abs(h - j) for h in humans for j in judges)
    if not expected:
        raise ValueError(f"undefined kappa for {dimension} in confusion.csv")
    large = sum(g > 1 for g in gaps)
    return dict(
        n=n,
        missing=CASES - n,
        exact=gaps.count(0) / n,
        within_one=(n - large) / n,
        mae=fmean(gaps),
        linear_weighted_kappa=1 - n * sum(gaps) / expected,
        bias=fmean(delta),
        mean_human=fmean(humans),
        mean_judge=fmean(judges),
        large_gaps=large,
        lower=sum(d < 0 for d in delta),
        higher=sum(d > 0 for d in delta),
    )


def verify(folder):
    counts = read_table(
        folder / "confusion.csv",
        ["dimension", "human"],
        [f"judge_{j}" for j in SCORES],
        {(d, str(h)) for d in DIMENSIONS for h in SCORES},
    )
    computed = {d: metrics(counts, d) for d in DIMENSIONS}
    released = read_table(
        folder / "calibration.csv",
        ["dimension"],
        computed[DIMENSIONS[0]].keys(),
        {(d,) for d in DIMENSIONS},
    )
    for dimension, scores in computed.items():
        for (field, value), text in zip(scores.items(), released[dimension,]):
            if isinstance(value, int):
                matches = text == str(value)
            else:
                matches = isclose(float(text), value, rel_tol=0, abs_tol=1e-12)
            if not matches:
                raise ValueError(f"{dimension} {field} is {text}, expected {value}")
    return computed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    try:
        checked = verify(args.results)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print("Verified strict calibration")
    for name, row in checked.items():
        print(
            f"{name:22} n={row['n']}  missing={row['missing']}  "
            f"linear weighted kappa={row['linear_weighted_kappa']:.3f}"
        )


if __name__ == "__main__":
    main()
