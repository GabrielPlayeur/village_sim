"""A villager's window: who they are, whom they like, what is on their mind, what they did today."""

import pygame
import ui
from speech import get_font

KINDS = {
    "observation": "seen",
    "overheard": "overheard",
    "heard": "heard",
    "whispered": "whispered",
    "conversation": "conversation",
    "own_action": "done",
    "background": "past",
    "finding": "finding",
}


PROFILE_STEP = 40  # pixels per notch of the mouse wheel


class CharacterSheet:
    def __init__(self, history, story, npc, size, tick, tab="profile"):
        self.history = history
        self.story = story
        self.npc = npc
        self.tab = tab
        self.rect = pygame.Rect(size[0] - 464, 80, 444, 640)
        x, y = self.rect.topleft
        self.close_button = ui.Button((self.rect.right - 46, y + 12, 32, 32), "X")
        self.tabs = {
            "profile": ui.Button((x + 20, y + 62, 128, 38), "Profile"),
            "memory": ui.Button((x + 158, y + 62, 128, 38), "Memory"),
            "today": ui.Button((x + 296, y + 62, 128, 38), "Today"),
        }
        self.profile = history.profile(npc)
        self.today_first = 0  # entries scrolled past in the Today tab
        self.profile_scroll = 0  # pixels scrolled in the Profile tab
        self.profile_max = 0  # how far it can go, known after each draw
        self.today_shown = 0
        self.tick = None
        self.show(tick)

    def show(self, tick):
        """Relations and memories as they are at this tick."""
        if tick != self.tick:
            self.tick = tick
            self.relations = self.history.relations(self.npc, tick)
            self.memories = self.history.memories(self.npc, tick)
            self.today = self.story.actions_of(self.npc, tick)

    def scroll_by(self, wheel):
        """Mouse wheel over the sheet: negative goes down, to the end of the profile
        or to earlier actions."""
        if self.tab == "profile":
            moved = self.profile_scroll - wheel * PROFILE_STEP
            self.profile_scroll = max(0, min(moved, self.profile_max))
        elif self.tab == "today":
            last = max(0, len(self.today) - 1)
            self.today_first = max(0, min(self.today_first - wheel, last))

    def click(self, pos):
        """Returns "close" if the cross was clicked."""
        if self.close_button.hit(pos):
            return "close"
        for name, button in self.tabs.items():
            if button.hit(pos):
                self.tab = name
        return None

    def draw(self, screen):
        ui.panel(screen, self.rect)
        x, y = self.rect.x + 20, self.rect.y + 18
        ui.paragraph(screen, self.profile.name, (x, y), 350, 34, ui.ACCENT, 1)
        self.close_button.draw(screen)
        for name, button in self.tabs.items():
            button.draw(screen, active=name == self.tab)
        top = self.rect.y + 120
        if self.tab == "profile":
            self._draw_profile(screen, x, top)
        elif self.tab == "memory":
            self._draw_memories(screen, x, top)
        else:
            self._draw_today(screen, x, top)

    def _draw_profile(self, screen, x, top):
        """Who they are, then whom they like. Scrolls when it does not fit."""
        view = pygame.Rect(self.rect.x + 8, top, self.rect.width - 16, self.rect.bottom - top - 12)
        screen.set_clip(view)
        y = top - self.profile_scroll
        width = self.rect.width - 56
        profile = self.profile
        age = f" · {profile.age} years old" if profile.age else ""
        y = ui.text(screen, ui.job(profile.role) + age, (x, y), 28) + 18
        if profile.backstory:
            y = self._section(screen, "Backstory", profile.backstory, x, y, width)
        if profile.routine:
            y = self._section(screen, "Routine", profile.routine, x, y, width)
        if profile.goals:
            goals = "\n".join(f"\u2022 {goal}" for goal in profile.goals)
            y = self._section(screen, "Goals", goals, x, y, width)
        if profile.secret:
            y = self._section(screen, "Secret", profile.secret, x, y, width, ui.HEART)
        y = ui.text(screen, "Relations", (x, y), 26, bold=True) + 12
        if not self.relations:
            y = ui.text(screen, "No known relations.", (x, y), 22, ui.MUTED) + 4
        for name, affinity in self.relations:
            ui.paragraph(screen, name, (x, y + 4), 200, 22, max_lines=1)
            for i, state in enumerate(ui.hearts(affinity)):
                ui.draw_heart(screen, (x + 225 + 27 * i, y + 10), state)
            number = f"{affinity:+d}" if affinity else "0"
            ui.text(screen, number, (x + 368, y + 4), 22, ui.MUTED)
            y += 36
        screen.set_clip(None)
        height = y + self.profile_scroll - top
        self.profile_max = max(0, height - view.height)
        self.profile_scroll = min(self.profile_scroll, self.profile_max)
        if self.profile_max:
            self._draw_scrollbar(screen, view, height)

    def _section(self, screen, title, content, x, y, width, color=ui.ACCENT):
        """A heading and its text, which may hold several lines. Returns the y below."""
        y = ui.text(screen, title, (x, y), 24, color, bold=True) + 4
        for line in content.split("\n"):
            y = ui.paragraph(screen, line, (x, y), width, 21, ui.TEXT, max_lines=12)
        return y + 14

    def _draw_scrollbar(self, screen, view, height):
        track = pygame.Rect(view.right - 8, view.y, 4, view.height)
        pygame.draw.rect(screen, (60, 60, 80), track, border_radius=2)
        size = max(30, track.height * view.height // height)
        free = track.height - size
        top = track.y + free * self.profile_scroll // self.profile_max
        pygame.draw.rect(screen, ui.MUTED, (track.x, top, track.width, size), border_radius=2)

    def _draw_memories(self, screen, x, y):
        if not self.memories:
            ui.text(screen, "No memories yet.", (x, y), 22, ui.MUTED)
        width = self.rect.width - 40
        for memory in self.memories:
            kind = KINDS.get(memory.kind, memory.kind)
            header = f"{kind} · importance {memory.importance}/10"
            y = ui.text(screen, header, (x, y), 20, ui.ACCENT) + 4
            y = ui.paragraph(screen, memory.content, (x, y), width, 21, max_lines=4)
            y += 14

    def _draw_today(self, screen, x, y):
        if not self.today:
            ui.text(screen, "Nothing done yet today.", (x, y), 22, ui.MUTED)
        width = self.rect.width - 40
        self.today_first = min(self.today_first, max(0, len(self.today) - 1))
        if self.today_first:
            y = ui.text(screen, f"{self.today_first} later above (scroll up)", (x, y), 19, ui.MUTED) + 8
        self.today_shown = 0
        for action in self.today[self.today_first :]:
            if y > self.rect.bottom - 150:
                break
            self.today_shown += 1
            header = f"{action.hour:02d}:00 \u00b7 {action.verb}"
            y = ui.paragraph(screen, header, (x, y), width, 21, ui.ACCENT, 2) + 2
            if action.refused:
                y = ui.paragraph(screen, action.refused, (x, y), width, 19, ui.MUTED, 2)
            for line in ui.fit_lines(action.thought, get_font(20, italic=True), width, 3):
                label = get_font(20, italic=True).render(line, True, ui.TEXT)
                screen.blit(label, (x, y))
                y += label.get_height() + 2
            y += 12
        hidden = len(self.today) - self.today_first - self.today_shown
        if hidden > 0:
            ui.text(screen, f"{hidden} earlier below (scroll down)", (x, self.rect.bottom - 34), 19, ui.MUTED)
