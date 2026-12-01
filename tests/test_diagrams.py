"""The visual documentation: diagrams, overview page and showcase."""

import re
import sys
from pathlib import Path

import pytest
from conftest import SMOKE, TEST_VILLAGE

from village.interview import main as interview_main
from village.run import main as run_main

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))  # these scripts import each other

import make_showcase  # noqa: E402
import overview_page  # noqa: E402

DIAGRAMS = overview_page.load_diagrams()


@pytest.mark.parametrize("diagram", DIAGRAMS, ids=lambda d: d.name)
def test_diagrams_have_their_exports_and_their_sources_exist(diagram):
    for extension in ("svg", "png"):
        assert (overview_page.EXPORT / f"{diagram.name}.{extension}").exists()
    current = diagram.sources.split("grey part")[0]
    for path in re.findall(r"`([\w/*]+(?:\.\w+|/))`", current):
        folders = (ROOT, ROOT / "src" / "village", overview_page.DIAGRAMS)
        assert any(any(folder.glob(path)) for folder in folders), path


def test_showcase_of_a_mock_run(tmp_path, monkeypatch):
    run_main(
        f"--scenario {SMOKE} --village {TEST_VILLAGE} --runs-dir {tmp_path}".split()
    )
    (run_dir,) = tmp_path.iterdir()
    questions = ROOT / "config" / "interviews" / "default.yaml"
    interview_main([str(run_dir), "--questions", str(questions)])
    for name in ("EXPORT", "SHOWCASE"):
        monkeypatch.setattr(make_showcase, name, tmp_path / name.lower())
    (tmp_path / "export").mkdir()
    page = make_showcase.build_showcase(make_showcase.Run(run_dir))
    for part in ("decide", "conversation", "graph", "interview", "metrics"):
        assert f'id="example-{part}"' in page
    assert "mock backend" in page
    assert len(list((tmp_path / "export").glob("*.svg"))) == 2
