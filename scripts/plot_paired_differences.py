"""Render strict paired differences against both reference configurations."""

import argparse
import json
from pathlib import Path


def render(report):
    source = report["strict"]
    ink, muted, green, red = "#132f33", "#486361", "#106458", "#913e36"
    paper, line = "#fafbf8", "#d1dedb"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" '
        'viewBox="0 0 1600 900" font-family="Arial, Helvetica, sans-serif">',
        "<title>Matched V1 score differences</title>",
        f'<rect width="1600" height="900" fill="{paper}"/>',
    ]

    def label(x, y, text, size, color=ink, weight=400, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}">{text}</text>'
        )

    def rule(y, color=line):
        parts.append(f'<path d="M52 {y}H1548" stroke="{color}" stroke-width="1.5"/>')

    label(52, 64, "How does V1 compare with Base and the teacher?", 46, weight=700)
    label(
        53,
        109,
        "Mean difference on the 1–5 scale   ·   Positive values favor V1",
        26,
        muted,
    )
    rule(139, ink)
    axes = [
        ("faithfulness", "Faithfulness"),
        ("character_consistency", "Character consistency"),
        ("plausibility", "Plausibility"),
        ("temporal_coherence", "Temporal coherence"),
    ]
    label(54, 186, "Reference", 23, muted, 700)
    label(310, 186, "V1", 23, muted, 700, "middle")
    for j, (_, title) in enumerate(axes):
        label(533 + j * 288, 186, title, 23, muted, 700, "middle")
    for index, (contrast, name, desc) in enumerate(
        [
            ("v1_minus_base", "Base", "Same size"),
            ("student_minus_teacher", "Teacher", "35B-A3B"),
        ]
    ):
        y = 211 + index * 280
        rule(y, ink)
        label(53, y + 124, name, 34, weight=700)
        label(54, y + 161, desc, 23, muted)
        for i, size in enumerate(["0.8B", "2B", "4B", "9B"]):
            row = y + 70 * i
            if i:
                parts.append(f'<path d="M260 {row}H1548" stroke="{line}"/>')
            label(310, row + 45, size, 27, ink, 700, "middle")
            stats = source[contrast][f"Qwen3.5-{size}-v1"]["axes"]
            for j, (axis, _) in enumerate(axes):
                center = 533 + 288 * j
                entry = stats[axis]
                delta = entry["mean_delta"]
                value = "—" if delta is None else f"{delta:+.2f}".replace("-", "−")
                if delta is not None and abs(delta) < 0.005:
                    value = "0.00"
                color = ink if value in ("0.00", "—") else green if delta > 0 else red
                label(center - 44, row + 46, value, 33, color, 700, "middle")
                label(
                    center + 63, row + 44, f"n={entry['n']}", 20, muted, 400, "middle"
                )
    rule(771, ink)
    label(
        53,
        820,
        "Each pair matches the story instance, seed, villager and question.",
        25,
    )
    label(
        53,
        860,
        "n counts pairs with two valid scores on that dimension. Differences use unrounded scores.",
        23,
        muted,
    )
    return "\n".join([*parts, "</svg>", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    svg = render(json.loads(args.summary.read_text(encoding="utf-8")))
    args.output_dir.mkdir(exist_ok=True, parents=True)
    (args.output_dir / "paired-differences.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
