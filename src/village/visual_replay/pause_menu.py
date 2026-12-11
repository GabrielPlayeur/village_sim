"""The menu on Escape: resume, information on the run, another run, quit."""

import pygame
import ui
from run_menu import STATUS_FR

ENTRIES = {
    "resume": "Reprendre",
    "info": "Infos du run",
    "runs": "Changer de run",
    "quit": "Quitter",
}
TASKS_FR = {
    "decide": "décisions",
    "speak": "répliques",
    "reflect": "réflexions",
    "summarize": "résumés",
    "narrate": "narrations",
}


class PauseMenu:
    def __init__(self, run, size):
        self.run = run
        self.page = "menu"  # or "info"
        width, height = size
        self.rect = pygame.Rect(0, 0, 360, 360)
        self.rect.center = (width // 2, height // 2)
        self.info_rect = pygame.Rect(0, 0, 640, 560)
        self.info_rect.center = self.rect.center
        self.buttons = {
            key: ui.Button(
                (self.rect.x + 50, self.rect.y + 90 + 62 * i, 260, 48), label
            )
            for i, (key, label) in enumerate(ENTRIES.items())
        }
        self.back_button = ui.Button(
            (self.info_rect.centerx - 90, self.info_rect.bottom - 70, 180, 48),
            "Retour",
        )

    def handle(self, event):
        """Returns "resume", "runs", "quit", or None."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.page == "menu":
                return "resume"
            self.page = "menu"
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.page == "info":
                if self.back_button.hit(event.pos):
                    self.page = "menu"
                return None
            for key, button in self.buttons.items():
                if button.hit(event.pos):
                    if key != "info":
                        return key
                    self.page = "info"
        return None

    def draw(self, screen):
        ui.shade(screen)
        if self.page == "info":
            self._draw_info(screen)
            return
        ui.panel(screen, self.rect)
        title = (self.rect.centerx - 52, self.rect.y + 30)
        ui.text(screen, "PAUSE", title, 44, ui.ACCENT, bold=True)
        for button in self.buttons.values():
            button.draw(screen)

    def _draw_info(self, screen):
        run, rect = self.run, self.info_rect
        ui.panel(screen, rect)
        x, y = rect.x + 30, rect.y + 24
        y = ui.text(screen, "Infos du run", (x, y), 36, ui.ACCENT, bold=True) + 18
        length = f"{run.days} jours" if run.days else "?"
        if run.ticks_run:
            length += f" ({run.ticks_run} heures simulées)"
        calls = ", ".join(
            f"{TASKS_FR.get(task, task)} {count}" for task, count in run.calls.items()
        )
        rows = [
            ("Modèle", run.model),
            ("Scénario", run.scenario),
            ("Graine", "?" if run.seed is None else str(run.seed)),
            ("Durée", length),
            ("Statut", STATUS_FR.get(run.status, run.status)),
            (
                "Appels au modèle",
                f"{sum(run.calls.values())} : {calls}" if calls else "?",
            ),
            ("Lancé le", run.date or "?"),
            ("Dossier", f"{run.path.parent.name}/{run.path.name}"),
        ]
        for label, value in rows:
            ui.text(screen, label, (x, y), 24, ui.MUTED)
            y = ui.paragraph(screen, value, (x + 190, y), rect.width - 250, 24) + 12
        self.back_button.draw(screen)
