"""First screen: pick a run in the list, with its context beside it."""

import pygame
import ui

ROW_HEIGHT = 40
STATUS = {"finished": "finished", "unfinished": "unfinished"}


class RunMenu:
    def __init__(self, runs, size, selected=None, error=""):
        """`selected` is the folder of the run to start on."""
        width, height = size
        self.runs = runs
        self.error = error
        self.list_rect = pygame.Rect(24, 96, 660, height - 120)
        self.detail_rect = pygame.Rect(700, 96, width - 724, height - 120)
        self.start_button = ui.Button(
            (self.detail_rect.centerx - 90, self.detail_rect.bottom - 70, 180, 48),
            "Open",
        )
        self.rows = (self.list_rect.height - 20) // ROW_HEIGHT
        self.scroll = 0
        paths = [run.path for run in runs]
        self.selected = 0
        self._select(paths.index(selected) if selected in paths else 0)

    def row_rect(self, index):
        top = self.list_rect.y + 10 + (index - self.scroll) * ROW_HEIGHT
        return pygame.Rect(
            self.list_rect.x + 10, top, self.list_rect.width - 20, ROW_HEIGHT - 4
        )

    def _select(self, index):
        self.selected = max(0, min(index, len(self.runs) - 1))
        # keep the selection on screen
        self.scroll = min(self.scroll, self.selected)
        self.scroll = max(self.scroll, self.selected - self.rows + 1)

    def _chosen(self):
        return self.runs[self.selected] if self.runs else None

    def handle(self, event):
        """Returns the run to open, "quit", or None."""
        if event.type == pygame.KEYDOWN:
            steps = {
                pygame.K_UP: -1,
                pygame.K_DOWN: 1,
                pygame.K_PAGEUP: -self.rows,
                pygame.K_PAGEDOWN: self.rows,
                pygame.K_HOME: -len(self.runs),
                pygame.K_END: len(self.runs),
            }
            if event.key in steps:
                self._select(self.selected + steps[event.key])
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._chosen()
            elif event.key == pygame.K_ESCAPE:
                return "quit"
        elif event.type == pygame.MOUSEWHEEL:
            last = max(0, len(self.runs) - self.rows)
            self.scroll = max(0, min(self.scroll - 3 * event.y, last))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.start_button.hit(event.pos):
                return self._chosen()
            for index in self._visible():
                if self.row_rect(index).collidepoint(event.pos):
                    self.selected = index
        return None

    def update(self, dt):
        pass

    def _visible(self):
        return range(self.scroll, min(self.scroll + self.rows, len(self.runs)))

    def draw(self, screen):
        screen.fill(ui.BACKGROUND)
        ui.text(screen, "Choose a run", (24, 20), 44, ui.ACCENT, bold=True)
        hint = "Up / Down: choose    Enter: open    Escape: quit"
        ui.text(screen, hint, (24, 64), 20, ui.MUTED)
        if self.error:
            ui.paragraph(
                screen, self.error, (360, 20), screen.get_width() - 384, 22, ui.ERROR, 3
            )
        ui.panel(screen, self.list_rect)
        ui.panel(screen, self.detail_rect)
        if not self.runs:
            message = (
                "No run in runs/. Unpack the evaluation runs: "
                "python scripts/runs_archive.py unpack"
            )
            where = (self.list_rect.x + 20, self.list_rect.y + 20)
            ui.paragraph(screen, message, where, self.list_rect.width - 40)
            return
        for index in self._visible():
            self._draw_row(screen, index)
        self._draw_detail(screen, self.runs[self.selected])
        self.start_button.draw(screen)

    def _draw_row(self, screen, index):
        run, rect = self.runs[index], self.row_rect(index)
        if index == self.selected:
            pygame.draw.rect(screen, ui.SELECTED, rect, border_radius=6)
        elif rect.collidepoint(pygame.mouse.get_pos()):
            pygame.draw.rect(screen, ui.HOVER, rect, border_radius=6)
        seed = "" if run.seed is None else f"seed {run.seed}"
        columns = [
            (run.scenario, 10, 190, ui.TEXT),
            (run.model, 210, 220, ui.ACCENT),
            (seed, 440, 80, ui.MUTED),
            (run.date, 530, 100, ui.MUTED),
        ]
        for content, x, width, color in columns:
            where = (rect.x + x, rect.y + 11)
            ui.paragraph(screen, content, where, width, 22, color, max_lines=1)

    def _draw_detail(self, screen, run):
        x, y = self.detail_rect.x + 20, self.detail_rect.y + 18
        width = self.detail_rect.width - 40
        y = ui.paragraph(screen, run.scenario, (x, y), width, 34, ui.ACCENT, 1) + 4
        y = ui.paragraph(screen, run.model, (x, y), width, max_lines=2)
        facts = [f"{len(run.villagers)} villagers" if run.villagers else ""]
        facts.append(f"{run.days} days" if run.days else "")
        facts.append(STATUS.get(run.status, run.status))
        line = " · ".join(f for f in facts if f)
        y = ui.text(screen, line, (x, y), 22, ui.MUTED) + 18

        y = ui.text(screen, "Context", (x, y), 26, bold=True) + 6
        situation = run.situation or "No context recorded."
        y = ui.paragraph(screen, situation, (x, y), width, max_lines=12) + 18

        if run.villagers:
            y = ui.text(screen, "Villagers", (x, y), 26, bold=True) + 6
            for name, role in run.villagers[:14]:
                line = f"{name} · {ui.job(role)}"
                y = ui.paragraph(screen, line, (x, y), width, 20, max_lines=1) + 2
        folder = f"{run.path.parent.name}/{run.path.name}"
        bottom = (x, self.start_button.rect.y - 56)
        ui.paragraph(screen, folder, bottom, width, 18, ui.MUTED, 3)
