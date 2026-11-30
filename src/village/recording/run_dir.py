"""Creates the folder of a run."""

import re
from datetime import datetime
from pathlib import Path

from village.models.content import ResolvedConfig


def create_run_dir(root: Path, config: ResolvedConfig, model: str) -> Path:
    """Create runs/<timestamp>_<scenario>_<model>_<seed>/ with the resolved config."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    scenario = config.scenario
    # Model names may contain slashes ("org/model").
    safe_model = re.sub(r"[^\w.-]+", "-", model)
    base = f"{stamp}_{scenario.name}_{safe_model}_{scenario.seed}"
    path, copy = root / base, 1
    while path.exists():
        copy += 1
        path = root / f"{base}_{copy}"
    (path / "snapshots").mkdir(parents=True)
    (path / "config.json").write_text(
        config.model_dump_json(indent=2), encoding="utf-8"
    )
    return path
