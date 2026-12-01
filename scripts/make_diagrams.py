"""Export docs/diagrams/*.md to SVG and PNG, and rebuild docs/engine_overview.html.

Example: python scripts/make_diagrams.py            # everything
         python scripts/make_diagrams.py 05 09      # only these diagrams
         python scripts/make_diagrams.py --page     # only the HTML page

Needs Node (npx). The browser used by mermaid-cli is looked up in the usual places; set
PUPPETEER_EXECUTABLE_PATH to choose one. The import graph needs uv and graphviz.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from overview_page import DIAGRAMS, EXPORT, load_diagrams, write_page

ROOT = Path(__file__).resolve().parent.parent
# Pinned, so that a new release does not silently change every picture.
MERMAID = "@mermaid-js/mermaid-cli@12.2.0"
CACHED_BROWSERS = (".cache/puppeteer", ".cache/ms-playwright")
BROWSERS = ("google-chrome", "chromium", "chromium-browser")


def browser() -> str | None:
    """A browser for mermaid-cli, or None to let it use its own."""
    if found := os.environ.get("PUPPETEER_EXECUTABLE_PATH"):
        return found
    for folder in CACHED_BROWSERS:
        for path in sorted((Path.home() / folder).rglob("chrome-headless-shell")):
            if path.is_file():
                return str(path)
    return next((path for name in BROWSERS if (path := shutil.which(name))), None)


def export(name: str, mermaid: str) -> None:
    """Write the SVG and the PNG of one diagram."""
    environment = dict(os.environ)
    if path := browser():
        environment["PUPPETEER_EXECUTABLE_PATH"] = path
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / f"{name}.mmd"
        source.write_text(mermaid, encoding="utf-8")
        for extension in ("svg", "png"):
            command = ["npx", "-y", "--prefer-offline", MERMAID, "-i", str(source)]
            command += ["-o", str(EXPORT / f"{name}.{extension}")]
            command += ["-c", str(DIAGRAMS / "mermaid.json")]
            command += ["--backgroundColor", "white", "--scale", "2", "--quiet"]
            # All SVGs end up in one page: their ids must differ.
            command += ["--svgId", f"d{name}"]
            if extension == "png":  # wide enough for a slide
                command += ["--size", "1600"]
            subprocess.run(command, check=True, env=environment)
    print(f"{name}: svg, png")


def export_imports() -> None:
    """Draw the real import graph, as a check of the codebase map."""
    if not (shutil.which("uvx") and shutil.which("dot")):
        print("imports: skipped (needs uvx and graphviz)")
        return
    command = ["uvx"]
    for package in ("pydantic", "pyyaml", "openai"):
        command += ["--with", package]
    command += ["pydeps", "src/village", "--max-bacon", "2", "--noshow"]
    # Our own modules only: libraries would hide them.
    command += ["--only", "village", "-o", str(EXPORT / "imports.svg")]
    subprocess.run(command, check=True, cwd=ROOT)
    print("imports: svg")


def main(argv: list[str] | None = None) -> None:
    """Export what was asked for, then rebuild the page."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="beginnings of diagram names")
    parser.add_argument("--page", action="store_true", help="only rebuild the page")
    args = parser.parse_args(argv)
    EXPORT.mkdir(exist_ok=True)
    if not args.page:
        wanted = tuple(args.names)
        for diagram in load_diagrams():
            if not wanted or diagram.name.startswith(wanted):
                try:
                    export(diagram.name, diagram.mermaid)
                except subprocess.CalledProcessError as error:
                    sys.exit(f"{diagram.name}: mermaid-cli failed ({error.returncode})")
        if not wanted:
            export_imports()
    print(f"Page: {write_page()}")


if __name__ == "__main__":
    main()
