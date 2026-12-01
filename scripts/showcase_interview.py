"""One question of an interview, for the overview page."""

import html
from pathlib import Path

from village.models.interview import Answer

QUESTION = "story"  # the widest one


def interview_section(run_dir: Path, names: dict[str, str]) -> str:
    """Every answer to one question, before and after the run; empty without interview."""
    path = run_dir / "interviews" / "default" / "answers.jsonl"
    if not path.exists():
        return ""
    lines = path.read_text(encoding="utf-8").splitlines()
    answers = [Answer.model_validate_json(line) for line in lines]
    chosen = [a for a in answers if a.question_id == QUESTION] or answers
    chosen = [a for a in chosen if a.question_id == chosen[0].question_id]
    cells = {(a.npc, a.phase): _cell(a) for a in chosen}
    rows = "".join(
        f"<tr><td>{names[npc]}</td><td>{cells.get((npc, 'start'), '')}</td>"
        f"<td>{cells.get((npc, 'end'), '')}</td></tr>"
        for npc in dict.fromkeys(a.npc for a in chosen)
    )
    return (
        '<section id="example-interview"><h2>Example: one interview question</h2>'
        f"<p>\u201c{html.escape(chosen[0].question)}\u201d</p>"
        "<table><thead><tr><th>NPC</th><th>Before the run</th><th>After the run</th>"
        f"</tr></thead><tbody>{rows}</tbody></table></section>"
    )


def _cell(answer: Answer) -> str:
    sources = ", ".join(answer.because_memory_ids) or "no memory"
    return f"{html.escape(answer.answer)}<br><small>{answer.emotion}; from {sources}</small>"
