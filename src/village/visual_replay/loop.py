"""The graphic replay: python src/village/visual_replay/loop.py [run folder]"""

import sys
from pathlib import Path

import pygame
import pytmx
from animation import load_sheet
from game import GameScreen
from run_data import RunInfo, find_runs, read_run
from run_menu import RunMenu

# this file is in src/village/visual_replay/: the project root is 3 levels up
ROOT = Path(__file__).resolve().parents[3]
MAP_PATH = ROOT / "assets" / "Map" / "map.tmx"
WALK_SHEET = ROOT / "assets" / "Character" / "Walk" / "16x16 Walk-Sheet.png"
IDLE_SHEET = ROOT / "assets" / "Character" / "Idle" / "16x16 Idle-Sheet.png"
RUN_ROOTS = [ROOT / "runs", ROOT / "docs" / "weekend" / "eval"]
SIZE = (1200, 900)
USAGE = "usage: python src/village/visual_replay/loop.py [run folder]"


def load_map():
    """The whole map drawn once on one surface."""
    tmx = pytmx.load_pygame(str(MAP_PATH))
    width, height = tmx.tilewidth, tmx.tileheight
    surface = pygame.Surface((tmx.width * width, tmx.height * height), pygame.SRCALPHA)
    for layer in tmx.visible_layers:
        if isinstance(layer, pytmx.TiledTileLayer):
            for x, y, image in layer.tiles():
                if image:
                    # anchored bottom left, as in Tiled (the Bakery tiles are taller)
                    top = y * height + height - image.get_height()
                    surface.blit(image, (x * width, top))
    return surface


class App:
    """Switches between the run list and the run being watched."""

    def __init__(self, screen, roots=RUN_ROOTS, run=None):
        self.screen = screen
        self.roots = roots
        self.map_surface = load_map()
        self.walk_animations = load_sheet(WALK_SHEET)
        self.idle_animations = load_sheet(IDLE_SHEET)
        self.running = True
        self.view = None
        if run:
            self.open(read_run(Path(run)))
        else:
            self.show_runs()

    def show_runs(self, selected=None, error=""):
        size = self.screen.get_size()
        self.view = RunMenu(find_runs(self.roots), size, selected, error)

    def open(self, run):
        try:
            self.view = GameScreen(
                run,
                self.map_surface,
                self.walk_animations,
                self.screen.get_size(),
                self.idle_animations,
            )
        except Exception as error:  # whatever is wrong with a run, keep the window
            message = f"Cannot open {run.path.name}: {error!r}"
            self.show_runs(run.path, message)

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        if not self.running:
            return
        action = self.view.handle(event)
        if action == "quit":
            self.running = False
        elif action == "runs":
            self.show_runs(self.view.run.path)
        elif isinstance(action, RunInfo):
            self.open(action)

    def update(self, dt):
        self.view.update(dt)

    def draw(self):
        self.view.draw(self.screen)


def run_folder(args):
    """The run named on the command line (folder or events.jsonl), if any."""
    if not args:
        return None
    if len(args) == 1:
        path = Path(args[0]).resolve()
        if path.name == "events.jsonl":
            path = path.parent
        if (path / "events.jsonl").is_file():
            return path
    sys.exit(USAGE)


def main(args):
    run = run_folder(args)
    pygame.init()
    screen = pygame.display.set_mode(SIZE)
    pygame.display.set_caption("Village Sim")
    clock = pygame.time.Clock()
    app = App(screen, run=run)
    while app.running:
        dt = clock.tick(60) / 1000
        for event in pygame.event.get():
            app.handle(event)
        app.update(dt)
        app.draw()
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main(sys.argv[1:])
