"""Pack the evaluation runs into small archives, and unpack them again.

Examples:
  python scripts/runs_archive.py unpack            # archives/eval/ -> runs/eval/
  python scripts/runs_archive.py pack              # runs/eval/ -> archives/eval/
  python scripts/runs_archive.py pack --force      # pack again what is already archived

Only runs/eval/ is archived: it holds the runs played by the server's models for the
evaluation, with the edge-case events in edge/. Pilot runs never are. A run folder (the folder
with an events.jsonl) becomes one archive, and so does runs/eval/reports/, at the same relative
path under archives/eval/.
Runs are text and compress about 80 times, so nothing is left out. One archive per run means
that adding a run adds a file and never changes the others: the repository stays light.
Archives that already exist, and folders that are already unpacked, are left alone.
"""

import argparse
import lzma
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs" / "eval"
ARCHIVES = ROOT / "archives" / "eval"
SUFFIX = ".tar.xz"
# folders of runs/eval/ that are not runs but are delivered
EXTRA_FOLDERS = ("reports",)


def units(root: Path) -> list[Path]:
    """The folders to archive: every run, and the extra folders."""
    runs = {events.parent for events in root.rglob("events.jsonl")}
    extra = {root / name for name in EXTRA_FOLDERS if (root / name).is_dir()}
    return sorted(runs | extra)


def pack(
    runs: Path = RUNS, archives: Path = ARCHIVES, force: bool = False
) -> list[Path]:
    """Archive each folder of `runs` that has no archive yet. Returns the new archives."""
    written = []
    for folder in units(runs):
        target = archives / folder.relative_to(runs).parent / (folder.name + SUFFIX)
        if target.exists() and not force:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(target, "w:xz", preset=9 | lzma.PRESET_EXTREME) as archive:
            archive.add(folder, arcname=folder.name)
        written.append(target)
    return written


def unpack(
    runs: Path = RUNS, archives: Path = ARCHIVES, force: bool = False
) -> list[Path]:
    """Extract each archive whose folder is missing. Returns the folders created."""
    created = []
    for source in sorted(archives.rglob("*" + SUFFIX)):
        relative = source.relative_to(archives)
        folder = runs / relative.parent / source.name.removesuffix(SUFFIX)
        if folder.exists() and not force:
            continue
        with tarfile.open(source, "r:xz") as archive:
            # the filter refuses paths that escape
            archive.extractall(folder.parent, filter="data")
        created.append(folder)
    return created


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["pack", "unpack"])
    parser.add_argument("--force", action="store_true", help="redo what already exists")
    args = parser.parse_args(argv)
    if args.action == "pack":
        done, where = pack(force=args.force), ARCHIVES
    else:
        done, where = unpack(force=args.force), RUNS
    print(f"{len(done)} {args.action}ed into {where.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
