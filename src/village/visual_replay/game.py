"""One run on screen: the map, the villagers, their sheets and the pause menu."""

import pygame
import ui
from Camera import Camera
from cards import Banner, IntroCard, RecapCard
from Character import HOUSE_EXITS
from clock import draw_clock
from character_sheet import CharacterSheet
from controls import ArrowButton
from dialogue_box import DialogueBox
from npc_data import RunHistory
from pause_menu import PauseMenu
from replay import Replay
from speech import get_font
from story import Action
from thought_card import ThoughtCard
from timeline_bar import Timeline
from tips import TipsWindow

# what a marker means when no decision explains it
MARKER_WORDS = {
    "talk": "in a conversation",
    "walk": "on the way",
    "noticed": "noticed a whisper",
    "duty": "neglected a duty",
    "think": "examining something",
}


class GameScreen:
    def __init__(self, run, map_surface, walk_animations, size, idle_animations=None):
        self.run = run
        self.size = size
        self.map_surface = map_surface
        self.replay = Replay(run.path, walk_animations, idle_animations)
        self.history = RunHistory(run.path)
        self.ticks_per_day = self.replay.story.ticks_per_day
        self.dialogue = DialogueBox(size)
        self.dialogue_for = None  # (step, summary) the box shows
        self.timeline = Timeline(self.replay.story, size)
        self.banner = None
        self.intro_card = None
        self.recap_card = None
        self.cards_for = None  # the step the cards show
        self.tips = None
        self.tips_button = ui.Button((size[0] - 60, 14, 44, 44), "?")
        self.camera = Camera(size, map_surface.get_size())
        middle = size[0] // 2
        self.arrows = [
            ArrowButton((middle - 36, 40), -1),
            ArrowButton((middle + 36, 40), +1),
        ]
        self.speed = 1
        self.dragging = False
        self.sheet = None
        self.card = None
        self.card_step = None
        self.pause = None
        self.pan_target = None  # where the camera is going on its own
        self.shown = None  # the step the camera last looked at

    def _tick(self):
        return self.replay.clock[2]

    def villager_at(self, pos):
        """The id of the villager under the mouse, the one drawn on top first."""
        for npc, character in reversed(list(self.replay.chars.items())):
            if character.hitbox(self.camera).collidepoint(pos):
                return npc
        return None

    def over_controls(self, pos):
        """True when the point is on a button, a window or the box, which take the click."""
        rects = [a.rect for a in self.arrows] + [self.tips_button.rect]
        if self.recap_card:
            rects.append(self.recap_card.skip_button.rect)
        if self.dialogue.visible:
            rects.append(self.dialogue.rect)
        if self.timeline.visible:
            rects.append(self.timeline.rect)
        for window in (self.tips, self.sheet, self.card):
            if window:
                rects.append(window.rect)
        return any(r.collidepoint(pos) for r in rects)

    def marker_at(self, pos):
        """The id of the villager whose action icon is under the mouse."""
        for npc, c in reversed(list(self.replay.chars.items())):
            if not c.marker or c.speech or (c.moving and c.marker != "walk"):
                continue
            if c.marker_rect(self.camera).collidepoint(pos):
                return npc
        return None

    def _open_card(self, npc):
        replay = self.replay
        character = replay.chars[npc]
        action = replay.moment.actions.get(npc)
        if action is None:
            verb = MARKER_WORDS.get(character.marker, character.marker or "")
            action = Action(npc, replay.moment.hour, verb, "", None)
        name = replay.story.name(npc).split()[0]
        job = ui.job(replay.story.npcs.get(npc, {}).get("role", ""))
        anchor = character.marker_rect(self.camera)
        self.card = ThoughtCard(action, name, job, anchor, self.size)
        self.card_step = replay.idx

    def handle(self, event):
        """Returns "runs" or "quit" when the player leaves, else None."""
        if self.pause:
            action = self.pause.handle(event)
            if action == "resume":
                self.pause = None
                return None
            return action

        if self.tips and self.tips.handle(event) == "close":
            self.tips = None
            return None
        if event.type == pygame.KEYDOWN:
            self._key(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2):
            self._click(event.pos, event.button)
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2):
            self.dragging = False
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            self.camera.pan(-event.rel[0], -event.rel[1])
            self.pan_target = None
        elif event.type == pygame.MOUSEWHEEL:
            mouse = pygame.mouse.get_pos()
            if self.sheet and self.sheet.rect.collidepoint(mouse):
                self.sheet.scroll_by(event.y)
            else:
                self.camera.zoom_at(mouse, 1.15**event.y)

        if self.sheet:
            self.sheet.show(self._tick())
        return None

    def _sync_dialogue(self):
        """Put the step's line, or Skip's summary, in the box."""
        replay = self.replay
        key = (replay.idx, replay.summary)
        if key == self.dialogue_for:
            return
        self.dialogue_for = key
        line = replay.line
        if line is None:
            self.dialogue.show(None, None, 0, 0, None, {})
            return
        info = replay.story.npcs.get(line.speaker, {})
        speaker = replay.chars.get(line.speaker)
        self.dialogue.show(
            line,
            replay.summary,
            replay.step.line + 1,
            len(replay.conversation.lines),
            info.get("role"),
            replay.story.names,
            speaker.portrait() if speaker else None,
        )

    def _sync_cards(self):
        """Banners for the whole moment, the starting facts, the end of a day."""
        replay = self.replay
        if replay.idx == self.cards_for:
            return
        self.cards_for = replay.idx
        story, step = replay.story, replay.step
        banners = replay.moment.banners
        if not (self.banner and self.banner.texts == banners):
            self.banner = Banner(banners, self.size) if banners else None
        facts = story.facts if replay.idx == 0 else []
        self.intro_card = IntroCard(facts, self.size) if facts else None
        self.recap_card = None
        if step.kind == "recap":
            _, changes = story.recap_of(step)
            groups = sum(1 for s in story.steps if s.kind == "recap" and s.moment == step.moment)
            page = ((step.group or 0) + 1, groups)
            self.recap_card = RecapCard(changes, story.names, self.size, page)

    def _next(self):
        """Right or a click on the box: finish typing the line first, then move on."""
        self._sync_dialogue()
        if self.dialogue.visible and not self.dialogue.done:
            self.dialogue.complete()
        else:
            self.replay.forward()

    def _key(self, key):
        if key == pygame.K_h:
            self.tips = TipsWindow(self.size)
        elif key == pygame.K_ESCAPE:
            if self.card:
                self.card = None
            elif self.sheet:
                self.sheet = None
            else:
                self.pause = PauseMenu(self.run, self.size)
                self.dragging = False
        elif key == pygame.K_RIGHT:
            self._next()
        elif key == pygame.K_LEFT:
            self.replay.back()
        elif key == pygame.K_SPACE:
            self.replay.auto = not self.replay.auto
        elif key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
            self.speed = min(self.speed * 2, 16)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.speed = max(self.speed // 2, 1)
        elif key == pygame.K_s:
            self.replay.skip()
        elif key == pygame.K_t:
            self.timeline.visible = not self.timeline.visible

    def _click(self, pos, button):
        if button == 1:
            if self.tips_button.hit(pos):
                self.tips = None if self.tips else TipsWindow(self.size)
                return
            if self.tips and self.tips.rect.collidepoint(pos):
                return
            if self.sheet and self.sheet.rect.collidepoint(pos):
                if self.sheet.click(pos) == "close":
                    self.sheet = None
                return
            if self.card and self.card.rect.collidepoint(pos):
                return
            self.card = None
            for arrow in self.arrows:
                if arrow.hit(pos):
                    if arrow.direction > 0:
                        self._next()
                    else:
                        self.replay.back()
                    return
            jump = self.timeline.handle_click(pos)
            if jump is not None:
                self.replay.goto(jump, animate=False)
                return
            if self.recap_card and self.recap_card.skip_button.hit(pos):
                self.replay.skip()
                return
            if self.dialogue.visible and self.dialogue.rect.collidepoint(pos):
                if self.dialogue.button.hit(pos) and self.replay.summary:
                    self.replay.forward()
                elif self.dialogue.button.hit(pos):
                    self.replay.skip()
                else:
                    self._next()
                return
            npc = self.marker_at(pos)
            if npc:
                self._open_card(npc)
                return
            npc = self.villager_at(pos)
            if npc:
                tab = self.sheet.tab if self.sheet else "profile"
                self.sheet = CharacterSheet(
                    self.history, self.replay.story, npc, self.size, self._tick(), tab
                )
                return
        self.dragging = True

    def update(self, dt):
        if self.pause:
            return
        self._follow(dt)
        dt *= self.speed
        still = not self.replay.auto  # paused: only the walks the player asked for go on
        for character in self.replay.characters:
            character.update(dt, still)
        self._sync_dialogue()
        bottom = self.timeline.rect.top - 8 if self.timeline.visible else self.size[1] - 20
        self.dialogue.set_bottom(bottom)
        self.dialogue.update(dt)
        # auto play waits while the player reads a sheet or the tips, and for the whole line
        if self.card and self.card_step != self.replay.idx:
            self.card = None
        reading = self.sheet is not None or self.tips is not None or self.card is not None
        self.replay.update(dt, advance=not reading and self.dialogue.done)
        self._sync_dialogue()
        self._sync_cards()
        if self.sheet:
            self.sheet.show(self._tick())

    def _follow(self, dt):
        """When a conversation starts off screen, the camera goes there."""
        replay = self.replay
        if replay.idx != self.shown:
            self.shown = replay.idx
            step = replay.step
            where = HOUSE_EXITS.get(replay.focus or "")
            if step.kind == "line" and step.line == 0 and where:
                sx, sy = self.camera.world_to_screen(where)
                margin = 80
                inside = margin <= sx <= self.size[0] - margin and margin <= sy <= self.size[1] - margin
                self.pan_target = None if inside else where
        if self.pan_target and self.camera.pan_to(self.pan_target, dt):
            self.pan_target = None

    def draw(self, screen):
        screen.fill((0, 0, 0))
        self.camera.draw(screen, self.map_surface)
        characters = self.replay.characters
        for character in characters:
            character.draw(screen, self.camera)
        for character in characters:  # markers first...
            character.draw_marker(screen, self.camera)
        for character in characters:  # ...so that speech is drawn over them
            character.draw_speech(screen, self.camera)
        self.replay.draw_filter(screen, self.camera)
        day, _, tick = self.replay.clock
        draw_clock(screen, (10, 10), tick, self.ticks_per_day, day, self.replay.auto, self.speed)
        hint = get_font(18).render("H: tips", True, ui.TEXT)
        floor = self.timeline.rect.top - 6 if self.timeline.visible else screen.get_height() - 8
        where = hint.get_rect(bottomleft=(14, floor))
        pygame.draw.rect(screen, (20, 20, 30), where.inflate(10, 6), border_radius=6)
        screen.blit(hint, where)
        self.tips_button.draw(screen)
        for arrow in self.arrows:
            arrow.draw(screen)
        self._sync_dialogue()
        self._sync_cards()
        self.timeline.draw(screen, self.replay.moment.tick)
        if self.banner and not self.recap_card:
            self.banner.draw(screen)
        for card in (self.intro_card, self.recap_card):
            if card:
                card.draw(screen)
        self.dialogue.draw(screen)
        if self.sheet:
            self.sheet.draw(screen)
        if self.card:
            self.card.draw(screen)
        if self.tips:
            self.tips.draw(screen)
        if self.pause:
            self.pause.draw(screen)
