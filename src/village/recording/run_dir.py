"""Creates the folder of a run, and reads it back."""

import re
from datetime import datetime
from pathlib import Path

from village.models.content import ResolvedConfig
from village.models.options import RunOptions


def create_run_dir(root: Path, config: ResolvedConfig, options: RunOptions) -> Path:
    """Create runs/<timestamp>_<scenario>_<model>_<seed>/ with all it takes to rerun."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    scenario = config.scenario
    # Model names may contain slashes ("org/model").
    models = sorted({choice.model or "" for choice in options.tasks.values()})
    safe_model = re.sub(r"[^\w.-]+", "-", "+".join(models))
    base = f"{stamp}_{scenario.name}_{safe_model}_{scenario.seed}"
    path, copy = root / base, 1
    while path.exists():
        copy += 1
        path = root / f"{base}_{copy}"
    (path / "snapshots").mkdir(parents=True)
    for name, content in (("config.json", config), ("run.json", options)):
        text = content.model_dump_json(indent=2)
        (path / name).write_text(text, encoding="utf-8")
    return path


def load_run_dir(path: Path) -> tuple[ResolvedConfig, RunOptions]:
    """What a run was started with."""
    config = (path / "config.json").read_text(encoding="utf-8")
    options = (path / "run.json").read_text(encoding="utf-8")
    return (
        ResolvedConfig.model_validate_json(config),
        RunOptions.model_validate_json(options),
    )
