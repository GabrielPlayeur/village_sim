"""The card opened by a click on an action icon: what the villager does, and why."""

import pygame
import ui
from speech import get_font

WIDTH = 380
PAD = 16


class ThoughtCard:
    def __init__(self, action, name, job, anchor, size):
        self.action = action
        self.title = f"{name} · {job} — {action.verb}" if job else f"{name} — {action.verb}"
        self.size = size
        title_lines = ui.fit_lines(self.title, get_font(22, bold=True), WIDTH - 2 * PAD, 2)
        refused = ui.fit_lines(action.refused or "", get_font(20), WIDTH - 2 * PAD, 3)
        thought = ui.fit_lines(action.thought or "", get_font(21, italic=True), WIDTH - 2 * PAD, 8)
        self.lines = (
            [(line, 22, ui.ACCENT, True, False) for line in title_lines]
            + [(line, 20, ui.MUTED, False, False) for line in refused if action.refused]
            + [(line, 21, ui.TEXT, False, True) for line in thought if action.thought]
        )
        height = 2 * PAD + sum(get_font(s).get_linesize() + 3 for _, s, _, _, _ in self.lines) + 14
        self.rect = pygame.Rect(0, 0, WIDTH, height)
        self.rect.midleft = (anchor.right + 12, anchor.centery + height // 2 - 18)
        self.rect.clamp_ip(pygame.Rect(0, 0, *size).inflate(-20, -20))

    def draw(self, screen):
        ui.panel(screen, self.rect)
        x, y = self.rect.x + PAD, self.rect.y + PAD
        previous = None
        for content, size, colour, bold, italic in self.lines:
            if previous is not None and previous != (colour, bold, italic):
                y += 6  # a little room between the title, the refusal and the thought
            label = get_font(size, bold=bold, italic=italic).render(content, True, colour)
            screen.blit(label, (x, y))
            y += get_font(size).get_linesize() + 3
            previous = (colour, bold, italic)
