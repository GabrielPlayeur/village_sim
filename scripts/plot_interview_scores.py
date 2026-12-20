"""Render four strict line charts and a combined overview from a study summary."""

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

SIZES = ("0.8B", "2B", "4B", "9B")
TEACHER = "qwen3.6-35b-a3b"
AXES = {
    "faithfulness": (
        "Faithfulness",
        "Does the available evidence support the villager’s claims?",
    ),
    "character_consistency": (
        "Character consistency",
        "Does the answer fit the villager’s goals, beliefs and relationships?",
    ),
    "plausibility": (
        "Plausibility",
        "Does the answer sound natural and relevant in a private conversation?",
    ),
    "temporal_coherence": (
        "Temporal coherence",
        "Does staying consistent or changing position make sense in light of experience?",
    ),
}
INK, MUTED, GRID = "#111827", "#4B5563", "#E0E6EF"
BLUE, PINK = "#2563EB", "#BE185D"
BASE_TEXT, V1_TEXT = "#1D4ED8", "#A51250"


def num(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


class Page:
    def __init__(self, title, description):
        self.out = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" '
            'viewBox="0 0 1920 1080" font-family="Arial, Helvetica, sans-serif" '
            'role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title>',
            f'<desc id="desc">{escape(description)}</desc>',
            '<rect width="1920" height="1080" fill="#FFFFFF"/>',
        ]

    def text(self, x, y, s, size, color=INK, weight=400, align="start", extra=""):
        self.out.append(
            f'<text x="{num(x)}" y="{num(y)}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{align}" {extra}>{escape(str(s))}</text>'
        )

    def line(self, x, y, x2, y2, color=GRID, width=2):
        self.out.append(
            f'<path d="M{num(x)} {num(y)} L{num(x2)} {num(y2)}" '
            f'stroke="{color}" stroke-width="{width}" fill="none"/>'
        )

    def title(self, title, sub):
        self.text(78, 79, title, 52, INK, 700)
        self.text(80, 128, sub, 27, MUTED)
        self.line(80, 162, 1840, 162)

    def svg(self):
        return "\n".join([*self.out, "</svg>", ""])


def marker(p, x, y, base, r):
    if base:
        p.out.append(
            f'<circle cx="{num(x)}" cy="{num(y)}" r="{num(r)}" '
            f'stroke="{BLUE}" stroke-width="{num(r * 0.41)}" fill="white"/>'
        )
    else:
        points = " ".join(
            f"{num(x + a * r)},{num(y + b * r)}"
            for a, b in [(0, -1.24), (1.24, 0), (0, 1.24), (-1.24, 0)]
        )
        p.out.append(
            f'<polygon points="{points}" stroke="#fff" stroke-width="2" fill="{PINK}"/>'
        )


def legend(p):
    for x, base, name in [(1364, True, "Base"), (1550, False, "V1  (fine-tuned)")]:
        p.line(x, 79, x + 68, 79, BLUE if base else PINK, 5)
        marker(p, x + 34, 79, base, 9.5)
        p.text(x + 84, 88, name, 26, INK, 700)


def series(data, axis, version):
    return [data[f"Qwen3.5-{s}-{version}", axis] for s in SIZES]


def reference(p, x, y, value, large=False):
    size = 30 if large else 25
    p.text(x, y, f"{value:.2f}", size, "#166534", 700, "end")
    p.text(x - 2.48 * size, y, "Teacher", size, MUTED, 400, "end")


def draw_plot(p, axis, data, left, right, top, bottom, single=False):
    """Use the four tested size categories. The y domain is common to all panels."""
    h = bottom - top
    px = [left + (right - left) * (0.07 + 0.86 * i / 3) for i in range(len(SIZES))]

    def ypos(v):
        return bottom - (v - 2) * h / 3

    tick = 27 if single else 23
    for i in range(7):
        v = 2 + i / 2
        y = ypos(v)
        major = i % 2 == 0
        if single or major:
            p.text(
                left - 24,
                y + tick * 0.34,
                f"{v:.1f}" if single else str(int(v)),
                tick,
                MUTED,
                400,
                "end",
            )
        p.line(
            left,
            y,
            right,
            y,
            "#B8C3D3" if i == 0 else GRID if major else "#EDF1F6",
            2 if major else 1.5,
        )
    for x, s in zip(px, SIZES):
        p.line(x, bottom, x, bottom + 7, "#A7B4C6", 2)
        p.text(
            x,
            bottom + (46 if single else 36),
            s,
            29 if single else 24,
            MUTED,
            700,
            "middle",
        )

    coords = [series(data, axis, v) for v in ("base", "v1")]
    for i, values in enumerate(coords):
        points = " ".join(f"{num(x)},{num(ypos(v))}" for x, (v, n) in zip(px, values))
        color = (BLUE, PINK)[i]
        p.out.append(
            f'<polyline fill="none" points="{points}" stroke="{color}" '
            f'stroke-width="{6 if single else 4.5}" '
            'stroke-linejoin="round" stroke-linecap="round"/>'
        )
    r = 12 if single else 8.6
    for i, values in enumerate(coords):
        for j, (x, (v, n)) in enumerate(zip(px, values)):
            y = ypos(v)
            above = v > coords[1 - i][j][0]
            p.out.append(
                f'<g data-axis="{axis}" data-model="{SIZES[j]}" '
                f'data-series="{("base", "v1")[i]}" data-n="{n}" data-score="{v}">'
            )
            marker(p, x, y, i == 0, r)
            label_y = (
                y - (25 if single else 16) if above else y + (49 if single else 36)
            )
            # Knock out only the thin grid behind the numbers, keeping paths legible.
            lw, lh = (74, 33) if single else (54, 24)
            p.out.append(
                f'<rect x="{num(x - lw / 2)}" y="{num(label_y - 0.84 * lh)}" '
                f'width="{lw}" height="{lh}" fill="#FFFFFF"/>'
            )
            p.text(
                x,
                label_y,
                f"{v:.2f}",
                33 if single else 24,
                (BASE_TEXT, V1_TEXT)[i],
                700,
                "middle",
            )
            p.out.append("</g>")


def counts(data, axes):
    ns = [n for a in axes for v in ("base", "v1") for _, n in series(data, a, v)]
    return f"{min(ns)}–{max(ns)}"


def charts(data, axis=None):
    if axis:
        title, sub = AXES[axis]
    else:
        title = "Interview scores by model size"
        sub = "Qwen3.5 students before and after fine-tuning   ·   Mean judge scores on a 1–5 scale"
    p = Page(title, sub + " Four model sizes are displayed as ordered categories.")
    p.title(title, sub)
    legend(p)
    if axis:
        p.text(108, 236, "Mean score (1–5)", 29, INK, 700)
        reference(p, 1828, 236, data[TEACHER, axis][0], True)
        draw_plot(p, axis, data, 175, 1810, 294, 866, True)
        p.text(992, 967, "Model size", 28, MUTED, 400, "middle")
    else:
        p.line(960, 190, 960, 971, GRID, 1.8)
        p.line(80, 579, 1840, 579, GRID, 1.8)
        for i, a in enumerate(AXES):
            x, y = 80 + (i % 2) * 925, 218 + (i // 2) * 413
            p.text(x, y, AXES[a][0], 35, INK, 700)
            reference(p, x + 832, y, data[TEACHER, a][0])
            draw_plot(p, a, data, x + 52, x + 823, y + 55, y + 287)
    p.line(80, 999, 1840, 999)
    n = counts(data, [axis] if axis else AXES)
    p.text(
        80,
        1048,
        f"Strict validation   ·   {n} valid scores per student model"
        + ("" if axis else " and dimension"),
        24,
        MUTED,
    )
    p.text(1840, 1048, "Teacher reference   ·   Qwen3.6-35B-A3B", 24, MUTED, 400, "end")
    return p.svg()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "summary", type=Path, help="summary.json from score_interviews.py"
    )
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    models = json.loads(args.summary.read_text(encoding="utf-8"))["strict"]["by_model"]
    data = {}
    for model in [f"Qwen3.5-{s}-{v}" for s in SIZES for v in ("base", "v1")] + [
        TEACHER
    ]:
        for axis in AXES:
            entry = models.get(model, {}).get(axis, {})
            value, n = entry.get("mean"), entry.get("n")
            if (
                type(value) not in (int, float)
                or not 1 <= value <= 5
                or type(n) is not int
                or n <= 0
            ):
                parser.error(f"missing or invalid mean for {model} / {axis}")
            data[model, axis] = value, n

    args.output_dir.mkdir(parents=True, exist_ok=True)
    figures = {"interview-scores": charts(data)}
    for i, axis in enumerate(AXES, 1):
        figures[f"{i:02}-{axis.replace('_', '-')}"] = charts(data, axis)
    for name, svg in figures.items():
        (args.output_dir / f"{name}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
