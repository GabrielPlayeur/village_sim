"""One run on screen: the map, the villagers, their sheets and the pause menu."""

import pygame
from Camera import Camera
from character_sheet import CharacterSheet
from controls import ArrowButton
from dialogue import MessageLog
from npc_data import RunHistory
from pause_menu import PauseMenu
from replay import Replay


class GameScreen:
    def __init__(self, run, map_surface, walk_animations, size):
        self.run = run
        self.size = size
        self.map_surface = map_surface
        self.log = MessageLog()
        self.replay = Replay(run.path / "events.jsonl", walk_animations, self.log)
        self.history = RunHistory(run.path)
        self.camera = Camera(size, map_surface.get_size())
        middle = size[0] // 2
        self.arrows = [
            ArrowButton((middle - 36, 40), -1),
            ArrowButton((middle + 36, 40), +1),
        ]
        self.speed = 1
        self.dragging = False
        self.sheet = None
        self.pause = None

    def _tick(self):
        return self.replay.clock[2]

    def villager_at(self, pos):
        """The id of the villager under the mouse, the one drawn on top first."""
        for npc, character in reversed(list(self.replay.chars.items())):
            if character.hitbox(self.camera).collidepoint(pos):
                return npc
        return None

    def handle(self, event):
        """Returns "runs" or "quit" when the player leaves, else None."""
        if self.pause:
            action = self.pause.handle(event)
            if action == "resume":
                self.pause = None
                return None
            return action

        if event.type == pygame.KEYDOWN:
            self._key(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2):
            self._click(event.pos, event.button)
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2):
            self.dragging = False
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self.camera.pan(-event.rel[0], -event.rel[1])
        elif event.type == pygame.MOUSEWHEEL:
            mouse = pygame.mouse.get_pos()
            if not (self.sheet and self.sheet.rect.collidepoint(mouse)):
                self.camera.zoom_at(mouse, 1.15**event.y)

        if self.sheet:
            self.sheet.show(self._tick())
        return None

    def _key(self, key):
        if key == pygame.K_ESCAPE:
            if self.sheet:
                self.sheet = None
            else:
                self.pause = PauseMenu(self.run, self.size)
                self.dragging = False
        elif key == pygame.K_RIGHT:
            self.replay.forward()
        elif key == pygame.K_LEFT:
            self.replay.back()
        elif key == pygame.K_SPACE:
            self.replay.auto = not self.replay.auto
        elif key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
            self.speed = min(self.speed * 2, 16)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.speed = max(self.speed // 2, 1)
        elif key == pygame.K_l:
            self.log.visible = not self.log.visible

    def _click(self, pos, button):
        if button == 1:
            if self.sheet and self.sheet.rect.collidepoint(pos):
                if self.sheet.click(pos) == "close":
                    self.sheet = None
                return
            for arrow in self.arrows:
                if arrow.hit(pos):
                    self.replay.step(arrow.direction)
                    return
            npc = self.villager_at(pos)
            if npc:
                tab = self.sheet.tab if self.sheet else "profile"
                self.sheet = CharacterSheet(
                    self.history, npc, self.size, self._tick(), tab
                )
                return
        self.dragging = True

    def update(self, dt):
        if self.pause:
            return
        dt *= self.speed
        for character in self.replay.characters:
            character.update(dt)
        # auto play waits while the player reads a sheet
        self.replay.update(dt, advance=self.sheet is None)
        if self.sheet:
            self.sheet.show(self._tick())

    def draw(self, screen):
        screen.fill((0, 0, 0))
        self.camera.draw(screen, self.map_surface)
        characters = self.replay.characters
        for character in characters:
            character.draw(screen, self.camera)
        for character in characters:  # status bubbles first...
            character.draw_status(screen, self.camera)
        for character in characters:  # ...so that speech is drawn over them
            character.draw_speech(screen, self.camera)
        self.replay.draw_filter(screen)
        self.replay.draw_hud(screen, self.speed)
        self.log.draw(screen)
        for arrow in self.arrows:
            arrow.draw(screen)
        if self.sheet:
            self.sheet.draw(screen)
        if self.pause:
            self.pause.draw(screen)
