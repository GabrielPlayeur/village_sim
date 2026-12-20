"""Rebuild the public SVGs from the published ratings without a model connection."""

from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from village.evaluation.protocol import ROOT


def test_rendering_matches_release(tmp_path: Path):
    scripts = ROOT / "scripts"
    summary = tmp_path / "summary.json"
    subprocess.run(
        [sys.executable, str(scripts / "score_interviews.py"), "--out", str(summary)],
        check=True,
    )
    for script in ["plot_interview_scores.py", "plot_paired_differences.py"]:
        subprocess.run(
            [sys.executable, str(scripts / script), str(summary), str(tmp_path)],
            check=True,
        )
    folder = ROOT / "evaluation/figures"
    charts = sorted(tmp_path.glob("*.svg"))
    assert len(charts) == 6
    for path in charts:
        assert path.read_bytes() == (folder / path.name).read_bytes()
        svg = ET.parse(path)
        if path.stem != "paired-differences":
            groups = svg.findall(".//*[@data-score]")
            assert len(groups) == (32 if path.stem == "interview-scores" else 8)
            assert {g.attrib["data-series"] for g in groups} == {"base", "v1"}
            assert all(0 < int(g.attrib["data-n"]) <= 280 for g in groups)
    ET.parse(folder / "evaluation-framework.svg")
