"""What the replay says on top of the map: banners, the starting facts, the end of a day."""

import pygame
import ui
from speech import get_font

BANNER_WIDTH = 760


class Banner:
    """News of the tick (announcements, neglected duties, examinations), top centre."""

    def __init__(self, texts, size):
        self.texts = list(texts)
        self.size = size
        font = get_font(21)
        self.rows = [ui.fit_lines(text, font, BANNER_WIDTH - 32, 8) for text in self.texts]
        height = 16 + sum(len(r) * (font.get_linesize() + 2) + 6 for r in self.rows)
        self.rect = pygame.Rect(0, 0, BANNER_WIDTH, height)
        self.rect.midtop = (size[0] // 2, 72)

    def draw(self, screen):
        surface = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        pygame.draw.rect(surface, (48, 38, 22, 225), surface.get_rect(), border_radius=10)
        pygame.draw.rect(surface, ui.ACCENT, surface.get_rect(), 2, border_radius=10)
        screen.blit(surface, self.rect)
        font = get_font(21)
        y = self.rect.y + 8
        for rows in self.rows:
            pygame.draw.circle(screen, ui.ACCENT, (self.rect.x + 14, y + 9), 3)
            for row in rows:
                screen.blit(font.render(row, True, ui.TEXT), (self.rect.x + 24, y))
                y += font.get_linesize() + 2
            y += 6


class IntroCard:
    """The facts the run starts from, on the first step."""

    def __init__(self, facts, size):
        self.facts = list(facts)
        width = min(760, size[0] - 80)
        font = get_font(23)
        self.rows = [ui.fit_lines(f, font, width - 60, 6) for f in self.facts]
        height = 80 + sum(len(r) * (font.get_linesize() + 2) + 10 for r in self.rows)
        self.rect = pygame.Rect(0, 0, width, height)
        self.rect.center = (size[0] // 2, size[1] // 2 - 80)

    def draw(self, screen):
        ui.panel(screen, self.rect)
        x, y = self.rect.x + 30, self.rect.y + 20
        y = ui.text(screen, "How it begins", (x, y), 32, ui.ACCENT, bold=True) + 14
        font = get_font(23)
        for rows in self.rows:
            for row in rows:
                screen.blit(font.render(row, True, ui.TEXT), (x, y))
                y += font.get_linesize() + 2
            y += 10


class RecapCard:
    """The end of a day: how one villager changed their mind about the others."""

    def __init__(self, changes, names, size, page=(1, 1)):
        self.changes = list(changes)
        self.names = names
        self.page = page
        width = min(820, size[0] - 80)
        self.note_width = width - 60
        font = get_font(20, italic=True)
        self.notes = [ui.fit_lines(c.note, font, self.note_width, 3) for c in self.changes]
        rows = sum(34 + len(n) * (font.get_linesize() + 1) + 10 for n in self.notes)
        height = min(110 + rows + 50, size[1] - 180)  # 50: the Skip button
        self.rect = pygame.Rect(0, 0, width, height)
        self.rect.midtop = (size[0] // 2, 80)
        self.skip_button = ui.Button((0, 0, 230, 34), "Skip the evening >>")
        self.skip_button.rect.bottomright = (self.rect.right - 20, self.rect.bottom - 12)

    def _name(self, npc):
        return (self.names.get(npc) or npc.capitalize()).split()[0]

    def draw(self, screen):
        ui.panel(screen, self.rect)
        x, y = self.rect.x + 30, self.rect.y + 18
        ui.text(screen, "The day is over", (x, y), 32, ui.ACCENT, bold=True)
        count = get_font(20).render(f"{self.page[0]} / {self.page[1]}", True, ui.MUTED)
        screen.blit(count, count.get_rect(topright=(self.rect.right - 24, y + 8)))
        y += 40
        if self.changes:
            who = self.names.get(self.changes[0].npc) or self.changes[0].npc.capitalize()
            y = ui.text(screen, f"What {who} thinks now", (x, y), 22, ui.MUTED) + 12
        font = get_font(20, italic=True)
        clip = screen.get_clip()
        screen.set_clip(self.rect.inflate(-4, -4))
        for change, note in zip(self.changes, self.notes):
            self._arrow_row(screen, (x, y), change)
            y += 34
            for row in note:
                screen.blit(font.render(row, True, ui.TEXT), (x + 10, y))
                y += font.get_linesize() + 1
            y += 10
        screen.set_clip(clip)
        self.skip_button.draw(screen)

    def _arrow_row(self, screen, pos, change):
        """ "Eustace -> Hamon" then the hearts before and after."""
        x, y = pos
        bold = get_font(22, bold=True)
        left = bold.render(self._name(change.npc), True, ui.TEXT)
        screen.blit(left, (x, y))
        x += left.get_width() + 8
        _arrow(screen, (x, y + 10), 16)
        x += 24
        right = bold.render(self._name(change.other), True, ui.TEXT)
        screen.blit(right, (x, y))
        x = max(x + right.get_width() + 20, pos[0] + 250)
        x = _hearts(screen, (x, y + 10), change.old)
        _arrow(screen, (x + 6, y + 10), 16)
        _hearts(screen, (x + 32, y + 10), change.new)


def _arrow(screen, start, length):
    x, y = start
    pygame.draw.line(screen, ui.MUTED, (x, y), (x + length - 5, y), 3)
    pygame.draw.polygon(screen, ui.MUTED, [(x + length, y), (x + length - 7, y - 5), (x + length - 7, y + 5)])


def _hearts(screen, start, affinity):
    x, y = start
    for i, state in enumerate(ui.hearts(affinity)):
        ui.draw_heart(screen, (x + 10 + 21 * i, y), state, size=16)
    return x + 10 + 21 * 5
