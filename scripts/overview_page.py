"""Build docs/engine_overview.html: one page that works offline."""

import base64
import html
import importlib
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIAGRAMS = ROOT / "docs" / "diagrams"
EXPORT = DIAGRAMS / "export"
PAGE = ROOT / "docs" / "engine_overview.html"
SHOWCASE = EXPORT / "showcase.html"  # written by make_showcase.py

# The rules each task's system prompt starts with, read from the code when the page is
# built, so that the page never shows an outdated prompt.
PROMPT_TASKS = ("decide", "speak", "summarize", "reflect", "narrate", "interview")

LEGEND = [
    ("llm", "LLM calls, and what goes into them"),
    ("code", "Pure code"),
    ("state", "State of the village and of its NPCs, in memory"),
    ("data", "Files: configuration, logs, datasets"),
    ("planned", "Planned, not in this code"),
]


@dataclass
class Diagram:
    """One file of docs/diagrams/."""

    name: str
    title: str
    mermaid: str
    text: str
    sources: str


def load_diagrams() -> list[Diagram]:
    """All diagrams, in order."""
    return [parse_diagram(path) for path in sorted(DIAGRAMS.glob("[0-9]*.md"))]


def parse_diagram(path: Path) -> Diagram:
    """Read a title, one Mermaid block, its explanation and its sources."""
    pattern = r"# (.+?)\n+```mermaid\n(.+?)\n```\n+(.+?)\n+Sources: (.+)"
    found = re.fullmatch(pattern, path.read_text(encoding="utf-8").strip(), re.DOTALL)
    if found is None:
        raise ValueError(f"{path.name} does not have the expected form")
    return Diagram(path.stem, *found.groups())


def write_page() -> Path:
    """Assemble the page from the exported SVGs and the last showcase."""
    diagrams = load_diagrams()
    showcase = SHOWCASE.read_text(encoding="utf-8") if SHOWCASE.exists() else ""
    links = [(d.name, f"{_number(d)} {d.title}") for d in diagrams]
    links.append(("prompts", "The prompts today"))
    links += re.findall(r'<section id="([^"]+)"><h2>([^<]+)</h2>', showcase)
    if (EXPORT / "imports.svg").exists():
        links.append(("imports", "Appendix: import graph"))
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Living Village engine</title>",
        f"<style>{(DIAGRAMS / 'overview.css').read_text(encoding='utf-8')}</style>",
        "</head><body><nav><strong>Living Village engine</strong><ol>",
        *[f'<li><a href="#{name}">{title}</a></li>' for name, title in links],
        "</ol></nav><main><h1>Living Village: how the engine works</h1>",
        "<p>A headless village simulation where an LLM drives every NPC. We set the "
        "starting situation, let the village live, and look at what comes out. Every "
        "run is fully logged: the logs feed the metrics and a fine-tuning dataset. "
        "Click a diagram to enlarge it.</p>",
        _legend(),
        *[_section(diagram) for diagram in diagrams],
        _prompts(),
        showcase,
        _imports(),
        "</main><script>",
        "for (const f of document.querySelectorAll('figure'))",
        "  f.onclick = () => f.classList.toggle('zoom');",
        "onkeydown = e => { if (e.key === 'Escape')",
        "  document.querySelector('.zoom')?.classList.remove('zoom'); };",
        "</script></body></html>",
    ]
    PAGE.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return PAGE


def inline(text: str) -> str:
    """HTML of a short text: escaped, with `code` spans."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text, quote=False))


def _number(diagram: Diagram) -> str:
    return diagram.name.split("_")[0].removeprefix("0")


def _legend() -> str:
    items = [f'<li><span class="{kind}"></span>{text}</li>' for kind, text in LEGEND]
    return f'<ul class="legend">{"".join(items)}</ul>'


def _section(diagram: Diagram) -> str:
    path = EXPORT / f"{diagram.name}.svg"
    if not path.exists():
        raise SystemExit(f"{path.name} is missing: run scripts/make_diagrams.py first")
    svg = path.read_text(encoding="utf-8")
    lines = "".join(f"<li>{inline(line)}</li>" for line in diagram.text.splitlines())
    return (
        f'<section id="{diagram.name}"><h2>{_number(diagram)} {diagram.title}</h2>'
        f"<figure>{svg}</figure><ul>{lines}</ul>"
        f'<p class="sources">Based on {inline(diagram.sources)}</p></section>'
    )


def _prompts() -> str:
    """The fixed part of every prompt, as the code has it now."""
    blocks = []
    for task in PROMPT_TASKS:
        module = importlib.import_module(f"village.agents.prompts.{task}")
        parts = [module._RULES_FULL, module._FORMAT]
        text = html.escape("\n\n".join(parts), quote=False)
        short = getattr(module, "_RULES_SHORT", None)
        extra = (
            f"<details><summary>short style (students)</summary><pre>"
            f"{html.escape(short, quote=False)}</pre></details>"
            if short
            else ""
        )
        blocks.append(f"<h3>{task}</h3><pre>{text}</pre>{extra}")
    return (
        '<section id="prompts"><h2>The prompts today</h2>'
        "<p>The rules and answer format that start each system prompt, read from "
        "<code>agents/prompts/</code> when this page was built. The rest of the system "
        "prompt (places, situation, the NPC's card) and the user message come from the "
        "context of each call: see the examples below.</p>"
        f"{''.join(blocks)}</section>"
    )


def _imports() -> str:
    path = EXPORT / "imports.svg"
    if not path.exists():
        return ""
    # An image and not inline SVG: graphviz reuses the same ids in every file.
    data = base64.b64encode(path.read_bytes()).decode()
    return (
        '<section id="imports"><h2>Appendix: import graph</h2><figure>'
        f'<img alt="Import graph of the village package" '
        f'src="data:image/svg+xml;base64,{data}"></figure>'
        "<p>Generated by pydeps from the import statements, to check diagram 1. An "
        "arrow goes from the imported module to the one that imports it.</p></section>"
    )
