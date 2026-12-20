"""First screen: pick a run in the list, with its context beside it.

Typing searches the list; the three drop-down lists above it filter it.
"""

import pygame
import ui
from speech import get_font

ROW_HEIGHT = 40
OPTION_HEIGHT = 32
MENU_ROWS = 12  # options shown at once in an open list
TOP = 146  # where the list starts, below the search bar and the filters
STATUS = {"finished": "finished", "unfinished": "unfinished"}
FILTERS = (  # name, what a run says about it
    ("Scenario", lambda run: run.scenario),
    ("Model", lambda run: run.model),
    ("Status", lambda run: run.status),
)


def searchable(run):
    """Everything the search looks into, lower case."""
    parts = [run.scenario, run.model, run.date, run.path.name, run.situation, run.status]
    if run.seed is not None:
        parts.append(f"seed {run.seed}")
    parts += [f"{name} {ui.job(role)}" for name, role in run.villagers]
    return " ".join(parts).lower()


class FilterButton:
    """A drop-down list: one value among those of the runs, or "all"."""

    def __init__(self, rect, name, values):
        self.rect = pygame.Rect(rect)
        self.name = name
        self.options = [None, *values]
        self.index = 0
        self.open = False
        self.first = 0  # first option shown when the list is long

    @property
    def value(self):
        return self.options[self.index]

    @property
    def rows(self):
        return min(len(self.options), MENU_ROWS)

    @property
    def menu_rect(self):
        height = self.rows * OPTION_HEIGHT + 8
        return pygame.Rect(self.rect.x, self.rect.bottom + 4, self.rect.width, height)

    def option_rect(self, index):
        """Where an option is drawn when the list is open."""
        top = self.menu_rect.y + 4 + (index - self.first) * OPTION_HEIGHT
        return pygame.Rect(self.rect.x + 4, top, self.rect.width - 8, OPTION_HEIGHT)

    def _shown(self):
        return range(self.first, self.first + self.rows)

    def toggle(self):
        self.open = not self.open
        if self.open:
            self.first = max(0, min(self.index, len(self.options) - self.rows))

    def scroll(self, wheel):
        last = len(self.options) - self.rows
        self.first = max(0, min(self.first - wheel, last))

    def choose_at(self, pos):
        """Picks the option under the mouse. False if the click was elsewhere."""
        for index in self._shown():
            if self.option_rect(index).collidepoint(pos):
                self.index = index
                return True
        return False

    def hit(self, pos):
        return self.rect.collidepoint(pos)

    def _label(self, option):
        return "all" if option is None else option

    def draw(self, screen):
        active = self.value is not None
        hover = self.rect.collidepoint(pygame.mouse.get_pos())
        color = ui.SELECTED if active else ui.HOVER if hover else (45, 45, 62)
        pygame.draw.rect(screen, color, self.rect, border_radius=8)
        pygame.draw.rect(screen, ui.BORDER, self.rect, 2, border_radius=8)
        font = get_font(20)
        label = f"{self.name}: {self._label(self.value)}"
        line = ui.fit_lines(label, font, self.rect.width - 44, 1)[0]
        image = font.render(line, True, ui.TEXT)
        screen.blit(image, image.get_rect(midleft=(self.rect.x + 10, self.rect.centery)))
        x, y = self.rect.right - 20, self.rect.centery
        arrow = [(x - 6, y + 3), (x + 6, y + 3), (x, y - 4)] if self.open else [
            (x - 6, y - 3),
            (x + 6, y - 3),
            (x, y + 4),
        ]
        pygame.draw.polygon(screen, ui.TEXT, arrow)

    def draw_menu(self, screen):
        """The open list, drawn over everything else."""
        pygame.draw.rect(screen, ui.BACKGROUND, self.menu_rect, border_radius=12)
        ui.panel(screen, self.menu_rect)
        font = get_font(20)
        for index in self._shown():
            rect = self.option_rect(index)
            if index == self.index:
                pygame.draw.rect(screen, ui.SELECTED, rect, border_radius=6)
            elif rect.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.rect(screen, ui.HOVER, rect, border_radius=6)
            line = ui.fit_lines(self._label(self.options[index]), font, rect.width - 16, 1)[0]
            image = font.render(line, True, ui.TEXT)
            screen.blit(image, image.get_rect(midleft=(rect.x + 8, rect.centery)))
        if len(self.options) > self.rows:
            menu = self.menu_rect
            more = len(self.options) - self.rows
            size = max(20, menu.height * self.rows // len(self.options))
            top = menu.y + (menu.height - size) * self.first // more
            pygame.draw.rect(screen, ui.MUTED, (menu.right - 8, top, 4, size), border_radius=2)


class RunMenu:
    def __init__(self, runs, size, selected=None, error=""):
        """`selected` is the folder of the run to start on."""
        width, height = size
        self.all_runs = runs
        self.runs = runs  # those that pass the search and the filters
        self.error = error
        self.query = ""
        self.blink = 0.0
        self.search_rect = pygame.Rect(24, 94, 360, 40)
        values = [sorted({get(run) for run in runs}) for _, get in FILTERS]
        widths = (210, 210, 160)
        left = self.search_rect.right + 12
        self.filters = []
        for (name, _), options, w in zip(FILTERS, values, widths):
            self.filters.append(FilterButton((left, 94, w, 40), name, options))
            left += w + 12
        self.reset_button = ui.Button((left, 94, width - 24 - left, 40), "Clear")
        self.list_rect = pygame.Rect(24, TOP, 660, height - TOP - 24)
        self.detail_rect = pygame.Rect(700, TOP, width - 724, height - TOP - 24)
        self.start_button = ui.Button(
            (self.detail_rect.centerx - 90, self.detail_rect.bottom - 70, 180, 48),
            "Open",
        )
        self.rows = (self.list_rect.height - 20) // ROW_HEIGHT
        self.scroll = 0
        self.selected = 0
        self._filter(selected)

    def row_rect(self, index):
        top = self.list_rect.y + 10 + (index - self.scroll) * ROW_HEIGHT
        return pygame.Rect(
            self.list_rect.x + 10, top, self.list_rect.width - 20, ROW_HEIGHT - 4
        )

    def _opened(self):
        return next((b for b in self.filters if b.open), None)

    def _matches(self, run):
        for button, (_, get) in zip(self.filters, FILTERS):
            if button.value is not None and get(run) != button.value:
                return False
        words = self.query.lower().split()
        text = searchable(run)
        return all(word in text for word in words)

    def _filter(self, keep=None):
        """Applies the search and the filters. Stays on the run chosen if it is still
        listed (`keep` is its folder), else goes back to the top."""
        if keep is None and self.runs:
            keep = self.runs[self.selected].path
        self.runs = [run for run in self.all_runs if self._matches(run)]
        paths = [run.path for run in self.runs]
        self.scroll = 0
        self._select(paths.index(keep) if keep in paths else 0)

    def _clear(self):
        self.query = ""
        for button in self.filters:
            button.index = 0
            button.open = False
        self._filter()

    def _select(self, index):
        self.selected = max(0, min(index, len(self.runs) - 1))
        # keep the selection on screen
        self.scroll = min(self.scroll, self.selected)
        self.scroll = max(self.scroll, self.selected - self.rows + 1)

    def _chosen(self):
        return self.runs[self.selected] if self.runs else None

    def handle(self, event):
        """Returns the run to open, "quit", or None."""
        opened = self._opened()
        if opened:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                opened.open = False
                return None
            if event.type == pygame.MOUSEWHEEL:
                opened.scroll(event.y)
                return None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if opened.choose_at(event.pos):
                    self._filter()
                opened.open = False
                if opened.hit(event.pos):
                    return None  # a click on its own button closes it
                if not any(b.hit(event.pos) for b in self.filters):
                    return None  # a click elsewhere only closes it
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
                if self.query:
                    self.query = ""
                    self._filter()
                else:
                    return "quit"
            elif event.key == pygame.K_BACKSPACE:
                self.query = self.query[:-1]
                self._filter()
            else:
                typed = getattr(event, "unicode", "")
                if typed and typed.isprintable():
                    self.query += typed
                    self._filter()
        elif event.type == pygame.MOUSEWHEEL:
            last = max(0, len(self.runs) - self.rows)
            self.scroll = max(0, min(self.scroll - 3 * event.y, last))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.filters:
                if button.hit(event.pos):
                    button.toggle()
                    return None
            if self.reset_button.hit(event.pos):
                self._clear()
            elif self.start_button.hit(event.pos) and self.runs:
                return self._chosen()
            for index in self._visible():
                if self.row_rect(index).collidepoint(event.pos):
                    self.selected = index
        return None

    def update(self, dt):
        self.blink = (self.blink + dt) % 1.0

    def _visible(self):
        return range(self.scroll, min(self.scroll + self.rows, len(self.runs)))

    def draw(self, screen):
        self._draw_screen(screen)
        opened = self._opened()
        if opened:
            opened.draw_menu(screen)

    def _draw_screen(self, screen):
        screen.fill(ui.BACKGROUND)
        ui.text(screen, "Choose a run", (24, 20), 44, ui.ACCENT, bold=True)
        hint = "Type to search    Up / Down: choose    Enter: open    Escape: clear / quit"
        ui.text(screen, hint, (24, 64), 20, ui.MUTED)
        count = f"{len(self.runs)} / {len(self.all_runs)} runs"
        label = get_font(20).render(count, True, ui.MUTED)
        screen.blit(label, label.get_rect(topright=(screen.get_width() - 24, 64)))
        self._draw_filters(screen)
        if self.error:
            ui.paragraph(
                screen, self.error, (360, 20), screen.get_width() - 384, 22, ui.ERROR, 3
            )
        ui.panel(screen, self.list_rect)
        ui.panel(screen, self.detail_rect)
        if not self.runs:
            message = (
                "No run matches the search and the filters."
                if self.all_runs
                else "No run in runs/. Unpack the evaluation runs: "
                "python scripts/runs_archive.py unpack"
            )
            where = (self.list_rect.x + 20, self.list_rect.y + 20)
            ui.paragraph(screen, message, where, self.list_rect.width - 40)
            return
        for index in self._visible():
            self._draw_row(screen, index)
        self._draw_detail(screen, self.runs[self.selected])
        self.start_button.draw(screen)

    def _draw_filters(self, screen):
        pygame.draw.rect(screen, (45, 45, 62), self.search_rect, border_radius=8)
        pygame.draw.rect(screen, ui.BORDER, self.search_rect, 2, border_radius=8)
        font = get_font(22)
        inner = self.search_rect.width - 24
        if self.query:
            shown = self.query
            while shown and font.size(shown)[0] > inner:
                shown = shown[1:]  # the end of what is typed stays in view
            label = font.render(shown, True, ui.TEXT)
        else:
            label = font.render("Search runs...", True, ui.MUTED)
        where = label.get_rect(midleft=(self.search_rect.x + 12, self.search_rect.centery))
        screen.blit(label, where)
        if self.blink < 0.5:
            x = where.x + (label.get_width() if self.query else 0) + 2
            pygame.draw.line(
                screen, ui.TEXT, (x, where.y + 2), (x, where.bottom - 2), 2
            )
        for button in self.filters:
            button.draw(screen)
        self.reset_button.draw(screen)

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
