"""The run on one line at the bottom of the screen (T): days, hours, what happened when."""

import bisect

import pygame
import ui
from speech import get_font
from story import hour_of

HEIGHT = 36
CONVERSATION = (240, 240, 240)
BANNER = (235, 195, 80)
RECAP = (235, 130, 170)


class Timeline:
    def __init__(self, story, size):
        self.story = story
        self.visible = False
        self.rect = pygame.Rect(20, size[1] - 20 - HEIGHT, size[0] - 40, HEIGHT)
        ticks = [m.tick for m in story.moments]
        self.ticks = ticks
        self.first, self.last = (ticks[0], ticks[-1]) if ticks else (0, 0)

    def x_of(self, tick):
        span = max(1, self.last - self.first)
        inner = self.rect.inflate(-24, 0)
        return inner.x + (tick - self.first) / span * inner.width

    def tick_at(self, x):
        inner = self.rect.inflate(-24, 0)
        k = min(1.0, max(0.0, (x - inner.x) / max(1, inner.width)))
        return round(self.first + k * (self.last - self.first))

    def handle_click(self, pos):
        """The step to jump to: the start of the last moment at or before the clicked tick."""
        if not (self.visible and self.rect.collidepoint(pos)) or not self.ticks:
            return None
        moment = max(0, bisect.bisect_right(self.ticks, self.tick_at(pos[0])) - 1)
        return self.story.first_step(moment)

    def draw(self, screen, tick):
        if not self.visible:
            return
        ui.panel(screen, self.rect)
        mid = self.rect.centery
        inner = self.rect.inflate(-24, 0)
        pygame.draw.line(screen, ui.MUTED, (inner.x, mid), (inner.right, mid), 2)
        tpd = self.story.ticks_per_day
        font = get_font(16)
        for t in range(self.first, self.last + 1):
            x = round(self.x_of(t))
            if t % tpd == 0:
                pygame.draw.line(screen, ui.BORDER, (x, self.rect.y + 4), (x, self.rect.bottom - 4), 2)
                day = font.render(f"Day {t // tpd + 1}", True, ui.ACCENT)
                screen.blit(day, (x + 4, self.rect.y + 3))
            elif hour_of(t, tpd) % 6 == 0:
                pygame.draw.line(screen, ui.MUTED, (x, mid - 5), (x, mid + 5), 1)
        for m in self.story.moments:
            x = round(self.x_of(m.tick))
            if m.recap:
                pygame.draw.circle(screen, RECAP, (x, mid), 5)
            elif m.banners:
                pygame.draw.circle(screen, BANNER, (x, mid), 4)
            elif m.conversations:
                pygame.draw.circle(screen, CONVERSATION, (x, mid), 3)
        cursor = round(self.x_of(tick))
        pygame.draw.polygon(
            screen, ui.ACCENT,
            [(cursor, mid + 2), (cursor - 7, self.rect.bottom - 2), (cursor + 7, self.rect.bottom - 2)],
        )
