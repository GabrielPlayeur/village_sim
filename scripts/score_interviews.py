"""Reproduce the released v0.4 tables and optionally verify all inputs offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from village.evaluation.judge_runner import plan, read_cases
from village.evaluation.protocol import ROOT, digest, save_json
from village.evaluation.ratings import CONDITION, read_ratings, summaries

RESULTS = ROOT / "evaluation/results"


def verify_inputs(folder, records, manifest):
    """Check the exported files, model / condition identities and request set."""
    hashes, cases = read_cases(folder)
    if hashes != manifest["source_sha256"]:
        raise ValueError("the source export differs from the reference archive")
    expected = {tuple(r[k] for k in CONDITION) for r in records}
    actual = {tuple(r[k] for k in CONDITION) for r, _ in cases}
    if actual != expected or len(cases) != len(records):
        raise ValueError("mismatched archive conditions")
    bodies = [c["request_sha256"] for c in plan(cases)["calls"]]
    if (
        len(set(bodies)) != 2 * len(records)
        or digest(sorted(bodies)) != manifest["requests_sha256"]
    ):
        raise ValueError("incomplete or changed request set")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-inputs", type=Path, metavar="EXPORT_DIR")
    parser.add_argument(
        "--out", type=Path, help="new output file for all summary tables"
    )
    args = parser.parse_args()
    manifest = json.loads((RESULTS / "manifest.json").read_text(encoding="utf-8"))
    path = RESULTS / "ratings.csv"
    if sha256(path.read_bytes()).hexdigest() != manifest["ratings_sha256"]:
        parser.error("the ratings file differs from the released version")
    records = read_ratings(path)
    report = summaries(records)
    if digest(report) != manifest["summary_sha256"]:
        parser.error("the recomputed tables differ from the released summary")
    if args.verify_inputs:
        verify_inputs(args.verify_inputs, records, manifest)
        print(f"Verified input archive and {2 * len(records)} distinct requests.")
    print("Strict results by model (means with valid counts)")
    print("Model                 Faithfulness    Character   Plausibility     Temporal")
    for model, scores in report["strict"]["by_model"].items():
        cells = [
            f"{v['mean']:.3f} ({v['n']})" if v["n"] else "missing"
            for v in scores.values()
        ]
        print(f"{model:22}" + "".join(f"{cell:>13}" for cell in cells))
    if args.out:
        if args.out.exists():
            parser.error("choose a new output file")
        save_json(args.out, report)


if __name__ == "__main__":
    main()
