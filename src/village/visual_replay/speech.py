from pathlib import Path
import pygame

STYLES = {
    "speech":  {"size": 22, "bold": True,  "italic": False, "bg": (255, 245, 200), "border": (120, 70, 20),
                "text": (40, 25, 10),  "max_w": 280, "alpha": 255},
    "talk":    {"size": 19, "bold": False, "italic": False, "bg": (255, 255, 255), "border": (60, 60, 60),
                "text": (20, 20, 20),  "max_w": 220, "alpha": 255},
    "whisper": {"size": 16, "bold": False, "italic": True,  "bg": (200, 205, 220), "border": (110, 115, 140),
                "text": (70, 75, 100), "max_w": 160, "alpha": 200},
    "task":    {"bg": (235, 245, 225), "border": (70, 110, 60), "alpha": 255},
}

EMOTION_BORDER = {   # contour selon l'émotion (neutral : contour du style)
    "angry": (190, 50, 40), "suspicious": (170, 120, 20), "sad": (60, 90, 170),
    "happy": (60, 150, 60), "curious": (150, 60, 170), "afraid": (110, 110, 110),
}

ICON_DIR = Path(__file__).resolve().parents[3] / "assets" / "icons"
ICON_FALLBACK = {"work": "Work", "rest": "Rest", "craft": "Craft", "expression": "Think", "leisure": "Relax",
                 "sleep": "zZz", "examine": "?!", "noticed": "?", "duty": "!"}

_fonts, _icons = {}, {}


def get_font(size, bold=False, italic=False):
    key = (size, bold, italic)
    if key not in _fonts:
        font = pygame.font.Font(None, size)
        font.set_bold(bold)
        font.set_italic(italic)
        _fonts[key] = font
    return _fonts[key]


def get_icon(name):
    if name not in _icons:
        path = ICON_DIR / f"{name}.png"
        if path.exists():
            _icons[name] = pygame.image.load(str(path)).convert_alpha()
        else:
            _icons[name] = get_font(24, bold=True).render(ICON_FALLBACK.get(name, name), True, (40, 40, 40))
    return _icons[name]


def wrap_text(text, font, max_width):
    lines, line = [], ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if font.size(test)[0] <= max_width or not line:
            line = test
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def bubble_around(content, st, pad=8, tail=8):
    w, h = content.get_width() + 2 * pad, content.get_height() + 2 * pad
    surf = pygame.Surface((w, h + tail), pygame.SRCALPHA)
    body = pygame.Rect(0, 0, w, h)
    pygame.draw.rect(surf, st["bg"], body, border_radius=8)
    pygame.draw.rect(surf, st["border"], body, width=2, border_radius=8)
    cx = w // 2
    tip = [(cx - 6, h - 2), (cx + 6, h - 2), (cx, h + tail)]
    pygame.draw.polygon(surf, st["bg"], tip)
    pygame.draw.lines(surf, st["border"], False, [tip[0], tip[2], tip[1]], 2)
    surf.blit(content, (pad, pad))
    if st["alpha"] < 255:
        surf.set_alpha(st["alpha"])
    return surf


def build_bubble(text, kind, border=None):
    st = {**STYLES[kind], **({"border": border} if border else {})}
    font = get_font(st["size"], st["bold"], st["italic"])
    lines = [font.render(l, True, st["text"]) for l in wrap_text(text, font, st["max_w"])]
    content = pygame.Surface((max(l.get_width() for l in lines), sum(l.get_height() for l in lines)), pygame.SRCALPHA)
    y = 0
    for l in lines:
        content.blit(l, (0, y))
        y += l.get_height()
    return bubble_around(content, st)


def shorten(text, max_words=14):
    words = text.split()
    return text if len(words) <= max_words else " ".join(words[:max_words]) + "..."


def reading_time(text, words_per_sec=3.5, lo=2.5, hi=15.0):
    return max(lo, min(hi, len(text.split()) / words_per_sec))


class Speech:
    def __init__(self, text, kind, target=None, emotion=None):
        if kind not in ("speech", "talk", "whisper"):
            raise ValueError(f"Type de parole inconnu : {kind!r}")
        self.kind, self.target = kind, target
        bubble_text = shorten(text).strip() or "..."
        if target is not None:
            bubble_text = f"to {target.name} : {bubble_text}"
        self.surface = build_bubble(bubble_text, kind, EMOTION_BORDER.get(emotion))


class TaskBubble:
    """Même interface que Speech (surface, remaining) : draw_speech fonctionne tel quel."""
    kind, target = "task", None

    def __init__(self, icon_name):
        self.surface = bubble_around(get_icon(icon_name), STYLES["task"])