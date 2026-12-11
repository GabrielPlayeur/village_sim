"""A villager's window: who they are and whom they like, and what is on their mind."""

import pygame
import ui

KINDS_FR = {
    "observation": "vu",
    "overheard": "surpris",
    "heard": "entendu",
    "whispered": "chuchoté",
    "conversation": "conversation",
    "own_action": "fait",
    "background": "passé",
    "finding": "découverte",
}


class CharacterSheet:
    def __init__(self, history, npc, size, tick, tab="profile"):
        self.history = history
        self.npc = npc
        self.tab = tab
        self.rect = pygame.Rect(size[0] - 464, 80, 444, 640)
        x, y = self.rect.topleft
        self.close_button = ui.Button((self.rect.right - 46, y + 12, 32, 32), "X")
        self.tabs = {
            "profile": ui.Button((x + 20, y + 62, 196, 38), "Profil"),
            "memory": ui.Button((x + 228, y + 62, 196, 38), "Mémoire"),
        }
        self.profile = history.profile(npc)
        self.tick = None
        self.show(tick)

    def show(self, tick):
        """Relations and memories as they are at this tick."""
        if tick != self.tick:
            self.tick = tick
            self.relations = self.history.relations(self.npc, tick)
            self.memories = self.history.memories(self.npc, tick)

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
        else:
            self._draw_memories(screen, x, top)

    def _draw_profile(self, screen, x, y):
        job = ui.job(self.profile.role)
        age = f" · {self.profile.age} ans" if self.profile.age else ""
        y = ui.text(screen, job + age, (x, y), 28) + 22
        y = ui.text(screen, "Relations", (x, y), 26, bold=True) + 12
        if not self.relations:
            ui.text(screen, "Aucune relation connue.", (x, y), 22, ui.MUTED)
        room = (self.rect.bottom - y - 10) // 36
        for name, affinity in self.relations[:room]:
            ui.paragraph(screen, name, (x, y + 4), 200, 22, max_lines=1)
            for i, state in enumerate(ui.hearts(affinity)):
                ui.draw_heart(screen, (x + 225 + 27 * i, y + 10), state)
            number = f"{affinity:+d}" if affinity else "0"
            ui.text(screen, number, (x + 368, y + 4), 22, ui.MUTED)
            y += 36

    def _draw_memories(self, screen, x, y):
        if not self.memories:
            ui.text(screen, "Aucun souvenir pour l'instant.", (x, y), 22, ui.MUTED)
        width = self.rect.width - 40
        for memory in self.memories:
            kind = KINDS_FR.get(memory.kind, memory.kind)
            header = f"{kind} · importance {memory.importance}/10"
            y = ui.text(screen, header, (x, y), 20, ui.ACCENT) + 4
            y = ui.paragraph(screen, memory.content, (x, y), width, 21, max_lines=4)
            y += 14
