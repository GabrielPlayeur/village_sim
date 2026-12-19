"""Recompute descriptive checks from a local export, without API requests."""

import argparse
import csv
import io
from pathlib import Path

from village.evaluation.diagnostics import citation_audit, sampling_baseline
from village.evaluation.protocol import _read_export


def write_table(path, rows):
    """Leave a different earlier analysis untouched."""
    if not rows:
        raise ValueError(f"no eligible records for {path.name}")
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: f"{v:.8f}" if isinstance(v, float) else v
                         for k, v in row.items()})
    content = table.getvalue().encode()
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError(f"refusing to replace {path}")
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as dest:
        dest.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, default=Path("runs/interview_export"))
    parser.add_argument("--out", type=Path, default=Path("runs/interview_report"))
    args = parser.parse_args()
    _, samples, meta, pairs = _read_export(args.export)
    rows = sampling_baseline(samples, meta, pairs)
    citations = citation_audit(samples, meta)
    write_table(args.out / "sampling.csv", rows)
    write_table(args.out / "citations.csv", citations)
    print(f"Matched conditions: {rows[-1]['conditions']}")
    print(f"Citation groups: {len(citations)}")


if __name__ == "__main__":
    main()
