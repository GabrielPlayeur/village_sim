"""The shared look of the menus: panels, buttons, text and hearts."""

import math

import pygame
from speech import get_font, wrap_text

BACKGROUND = (22, 24, 32)
PANEL = (32, 32, 46, 242)
HOVER = (75, 75, 100)
SELECTED = (88, 80, 50)
BORDER = (230, 230, 230)
TEXT = (235, 235, 235)
MUTED = (160, 160, 178)
ACCENT = (225, 205, 120)
ERROR = (240, 120, 110)
HEART = (225, 60, 80)
BROKEN = (140, 115, 165)

JOBS_FR = {
    "guard": "Garde",
    "farmer": "Fermier·ère",
    "tavern_keeper": "Tavernier·ère",
    "baker": "Boulanger·ère",
    "apprentice": "Apprenti·e",
    "villager": "Villageois·e",
}


def job(role):
    return JOBS_FR.get(role, role)


def panel(screen, rect):
    surface = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(surface, PANEL, surface.get_rect(), border_radius=12)
    pygame.draw.rect(surface, BORDER, surface.get_rect(), 2, border_radius=12)
    screen.blit(surface, rect)


def shade(screen):
    """Darken everything behind a menu."""
    veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    veil.fill((0, 0, 0, 140))
    screen.blit(veil, (0, 0))


def text(screen, content, pos, size=24, color=TEXT, bold=False):
    """One line of text. Returns the y below it."""
    label = get_font(size, bold=bold).render(content, True, color)
    screen.blit(label, pos)
    return pos[1] + label.get_height()


def fit_lines(content, font, width, max_lines):
    """Wrap to the width, breaking words too long for a line, and cut with "..."."""
    lines = []
    for line in wrap_text(content, font, width):
        while font.size(line)[0] > width and len(line) > 1:
            cut = len(line) - 1
            while cut > 1 and font.size(line[:cut])[0] > width:
                cut -= 1
            lines.append(line[:cut])
            line = line[cut:]
        lines.append(line)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and font.size(last + "...")[0] > width:
            last = last[:-1]
        lines = lines[: max_lines - 1] + [last + "..."]
    return lines


def paragraph(screen, content, pos, width, size=22, color=TEXT, max_lines=20):
    """Wrapped text. Returns the y below it."""
    x, y = pos
    for line in fit_lines(content, get_font(size), width, max_lines):
        y = text(screen, line, (x, y), size, color) + 2
    return y


class Button:
    def __init__(self, rect, label):
        self.rect = pygame.Rect(rect)
        self.label = label

    def hit(self, pos):
        return self.rect.collidepoint(pos)

    def draw(self, screen, active=False):
        hover = self.rect.collidepoint(pygame.mouse.get_pos())
        color = SELECTED if active else HOVER if hover else (45, 45, 62)
        pygame.draw.rect(screen, color, self.rect, border_radius=8)
        pygame.draw.rect(screen, BORDER, self.rect, 2, border_radius=8)
        label = get_font(26, bold=True).render(self.label, True, TEXT)
        screen.blit(label, label.get_rect(center=self.rect.center))


def hearts(affinity):
    """Five hearts for an affinity from -5 to 5: full if liked, broken if disliked."""
    count = min(abs(affinity), 5)
    state = "full" if affinity > 0 else "broken"
    return [state] * count + ["empty"] * (5 - count)


def draw_heart(screen, center, state, size=20):
    cx, cy = center
    scale = size / 32
    outline = [
        (
            cx + 16 * math.sin(t) ** 3 * scale,
            cy
            - (
                13 * math.cos(t)
                - 5 * math.cos(2 * t)
                - 2 * math.cos(3 * t)
                - math.cos(4 * t)
            )
            * scale,
        )
        for t in (2 * math.pi * i / 30 for i in range(30))
    ]
    if state == "empty":
        pygame.draw.polygon(screen, (110, 110, 128), outline, 2)
        return
    pygame.draw.polygon(screen, HEART if state == "full" else BROKEN, outline)
    if state == "broken":
        crack = [(0, -6), (-3, -1), (2, 3), (-1, 8), (0, 15)]
        points = [(cx + x * scale, cy + y * scale) for x, y in crack]
        pygame.draw.lines(screen, PANEL[:3], False, points, 2)
