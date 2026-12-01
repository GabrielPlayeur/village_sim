"""Draw who likes whom as an SVG."""

import html
import math

SIZE, RADIUS, DOT = 640, 225, 46
CENTER = SIZE / 2
POSITIVE, NEGATIVE = "#2563eb", "#dc2626"
BEND = 26  # so that A -> B and B -> A do not overlap


def affinity_svg(
    affinity: dict[str, dict[str, int]], labels: dict[str, tuple[str, str]], uid: str
) -> str:
    """One arrow per directed pair that is not neutral. `labels`: id -> (name, role)."""
    places = {
        npc: _place(number, len(labels)) for number, npc in enumerate(sorted(labels))
    }
    pairs = [
        (who, about, value)
        for who, row in affinity.items()
        for about, value in row.items()
        if value
    ]
    # Weak feelings first, so that strong ones are drawn over them.
    pairs.sort(key=lambda pair: abs(pair[2]))
    return "".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}" '
            'role="img" font-family="Arial, Helvetica, sans-serif">',
            f'<rect width="{SIZE}" height="{SIZE}" fill="#fff"/>',
            _marker(f"{uid}-pos", POSITIVE),
            _marker(f"{uid}-neg", NEGATIVE),
            *[_arrow(places[a], places[b], value, uid) for a, b, value in pairs],
            *[_node(places[npc], *labels[npc]) for npc in sorted(labels)],
            "</svg>",
        ]
    )


def _place(number: int, count: int) -> tuple[float, float]:
    angle = 2 * math.pi * number / count - math.pi / 2
    return CENTER + RADIUS * math.cos(angle), CENTER + RADIUS * math.sin(angle)


def _marker(name: str, color: str) -> str:
    return (
        f'<marker id="{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" '
        'markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">'
        f'<path d="M0 0L10 5L0 10z" fill="{color}"/></marker>'
    )


def _arrow(
    start: tuple[float, float], end: tuple[float, float], value: int, uid: str
) -> str:
    (x1, y1), (x2, y2) = start, end
    length = math.hypot(x2 - x1, y2 - y1)
    # The control point is beside the middle, always on the arrow's own left.
    middle = (
        (x1 + x2) / 2 - BEND * (y2 - y1) / length,
        (y1 + y2) / 2 + BEND * (x2 - x1) / length,
    )
    (x1, y1), (x2, y2) = _edge(start, middle), _edge(end, middle)
    color, kind = (POSITIVE, "pos") if value > 0 else (NEGATIVE, "neg")
    return (
        f'<path d="M{x1:.1f} {y1:.1f}Q{middle[0]:.1f} {middle[1]:.1f} {x2:.1f} {y2:.1f}" '
        f'fill="none" stroke="{color}" stroke-width="{abs(value)}" '
        f'stroke-opacity="{0.25 + 0.12 * abs(value):.2f}" '
        f'marker-end="url(#{uid}-{kind})"/>'
    )


def _edge(
    node: tuple[float, float], toward: tuple[float, float]
) -> tuple[float, float]:
    """The point of the node's circle that faces another point."""
    dx, dy = toward[0] - node[0], toward[1] - node[1]
    length = math.hypot(dx, dy)
    return node[0] + DOT * dx / length, node[1] + DOT * dy / length


def _node(place: tuple[float, float], name: str, role: str) -> str:
    x, y = place
    words = html.escape(role).split()
    lines = [" ".join(words[:-1]), words[-1]] if len(words) > 1 else words
    texts = "".join(
        f'<text x="{x:.1f}" y="{y + 12 + 13 * n:.1f}" font-size="11">{line}</text>'
        for n, line in enumerate(lines)
    )
    return (
        f'<g text-anchor="middle" fill="#111827"><circle cx="{x:.1f}" cy="{y:.1f}" '
        f'r="{DOT}" fill="#fef3c7" stroke="#b45309"/><text x="{x:.1f}" y="{y - 4:.1f}" '
        f'font-size="15" font-weight="bold">{html.escape(name)}</text>{texts}</g>'
    )
