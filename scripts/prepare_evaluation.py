"""Prepare interviews from the archived evaluation runs without calling a model.

From the repository root:
    python scripts/runs_archive.py unpack
    python scripts/prepare_evaluation.py
"""

import argparse
import lzma
import tarfile
from pathlib import Path

from village.evaluation.dataset import build

QUESTIONS = Path(__file__).resolve().parents[1] / "config/interviews/default.yaml"


def check_archive(path: Path, run: Path) -> None:
    """Unpack skips existing folders, so check the six inputs for stale data."""
    folder = "interviews/default"
    pending = {
        "config.json",
        "run.json",
        "summary.json",
        f"{folder}/answers.jsonl",
        f"{folder}/calls.jsonl",
        f"{folder}/summary.json",
    }
    with tarfile.open(path, "r|xz") as archive:
        for member in archive:
            name = member.name.removeprefix(run.name + "/")
            if not member.isfile() or name not in pending:
                continue
            with archive.extractfile(member) as source:
                if source.read() != (run / name).read_bytes():
                    raise ValueError(f"{run / name} differs from archive {path}")
            pending.remove(name)
    if pending:
        raise ValueError(f"missing from archive {path}: {sorted(pending)}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("runs/interview_export"))
    args = parser.parse_args(argv)

    # The archive inventory excludes reports.tar.xz and local experiments.
    archives = sorted(Path("archives/eval").glob("*/*.tar.xz"))
    runs = [
        Path("runs/eval") / path.parent.name / path.name.removesuffix(".tar.xz")
        for path in archives
    ]
    if not runs:
        parser.error("no archives in archives/eval/<model>/ (run from repository root)")
    missing = [run for run in runs if not run.is_dir()]
    if missing:
        parser.error(
            f"{len(missing)} missing runs, including {missing[0]}. "
            "Run python scripts/runs_archive.py unpack first."
        )
    try:
        for path, run in zip(archives, runs, strict=True):
            check_archive(path, run)
        stats = build(runs, QUESTIONS, args.out)
    except (OSError, ValueError, EOFError, tarfile.TarError, lzma.LZMAError) as error:
        parser.error(str(error))

    total = stats["total"]
    print(f"{stats['runs']} runs, {total['answers']} answers, {total['valid']} valid")
    for kind, count in stats["pairs"].items():
        print(f"{kind}: {count['total']} pairs")
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()
