"""The window listing the controls, opened with H or the "?" button."""

import pygame
import ui

ROWS = [
    ("Left / Right", "step"),
    ("Space", "auto play"),
    ("+ / -", "speed"),
    ("S", "skip conversation or evening"),
    ("T", "timeline"),
    ("Click a villager", "sheet"),
    ("Click an icon", "thought"),
    ("Drag, wheel", "move, zoom"),
    ("Escape", "pause"),
    ("H", "tips"),
]


class TipsWindow:
    def __init__(self, size):
        self.rect = pygame.Rect(0, 0, 480, 110 + 36 * len(ROWS))
        self.rect.center = (size[0] // 2, size[1] // 2)
        self.close_button = ui.Button((self.rect.right - 46, self.rect.y + 12, 32, 32), "X")

    def handle(self, event):
        """Returns "close" when the window should go."""
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_h, pygame.K_ESCAPE):
            return "close"
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.close_button.hit(event.pos):
                return "close"
        return None

    def draw(self, screen):
        ui.panel(screen, self.rect)
        x, y = self.rect.x + 28, self.rect.y + 20
        y = ui.text(screen, "Tips", (x, y), 38, ui.ACCENT, bold=True) + 20
        self.close_button.draw(screen)
        for key, what in ROWS:
            ui.text(screen, key, (x, y), 24, ui.ACCENT, bold=True)
            ui.text(screen, what, (x + 220, y), 24)
            y += 36
