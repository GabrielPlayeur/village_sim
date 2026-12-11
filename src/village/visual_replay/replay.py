"""From a step of the story to the villagers on screen.

What is shown depends only on the step number, so the player can go forward and back.
Walks, strolls, typing and Skip's summary are passing things on top of it.
"""

import pygame
from Character import CHARACTER_HOUSE_POSITIONS, HOUSE_EXITS, ROLE_TINTS, Character
from speech import reading_time
from story import Story

PERIOD_TINT = {
    "morning": (255, 248, 235),
    "afternoon": (255, 255, 255),
    "evening": (255, 205, 160),
    "night": (90, 100, 165),
}

LIT = ("evening", "night")  # periods with lit windows
GLOW = (120, 80, 30)  # added to the map around a lit window
GLOW_RADIUS = 40  # world pixels
HOLD_TICK = 2.5  # seconds (auto mode) on a tick step
STAGGER = 0.6  # seconds between two villagers leaving by the same way


def sprite_role(info):
    """The sprite of a villager: their job, or one of three villager colours."""
    role = info.get("role", "villager")
    if role == "villager":
        home = str(info.get("home", ""))
        role = f"villager_{home[-1]}" if home and home[-1] in "123" else "villager_1"
    return role if role in ROLE_TINTS else "villager_1"


class Replay:
    def __init__(self, run_dir, walk_animations, idle_animations=None):
        self.story = Story(run_dir)
        self.auto = False
        self.hold = 0.0
        self.idx = -1
        self.summary = None
        self.pending = []  # departures put off: [seconds left, npc, destination]
        self.chars = {}
        for npc, info in self.story.npcs.items():
            self.chars[npc] = Character(
                npc.capitalize(),
                sprite_role(info),
                walk_animations,
                pos=(0, 0),
                idle_animations=idle_animations,
            )
        self.characters = list(self.chars.values())
        for c in self.characters:
            c.crowd = self.characters
        self.goto(0, animate=False)

    # ------------------------------------------------------------ what is shown

    @property
    def step(self):
        return self.story.steps[self.idx]

    @property
    def moment(self):
        return self.story.moments[self.step.moment]

    @property
    def conversation(self):
        step = self.step
        if step.kind != "line":
            return None
        return self.moment.conversations[step.conversation]

    @property
    def line(self):
        conversation = self.conversation
        return conversation.lines[self.step.line] if conversation else None

    @property
    def focus(self):
        """Where the conversation being played takes place."""
        conversation = self.conversation
        return conversation.location if conversation else None

    @property
    def clock(self):
        moment = self.moment
        return moment.day, moment.period, moment.tick

    # ------------------------------------------------------------ moving between steps

    def walking(self):
        return bool(self.pending) or any(c.itinerary[0] for c in self.characters)

    def _snap(self):
        """End every walk and every put-off departure at once."""
        for _, npc, dest in self.pending:
            self.chars[npc].teleport(dest)
        self.pending = []
        for c in self.characters:
            if c.itinerary[0]:  # also a walk set off this very frame
                c.teleport(c.itinerary[2])

    def _stagger(self, moves):
        """moves: [(npc, destination)]. Two villagers whose routes share a point leave at least
        STAGGER seconds apart."""
        delays, done = {}, []
        for npc, dest in moves:
            route = {(round(p.x), round(p.y)) for p in self.chars[npc].build_itinerary(dest)[0]}
            delays[npc] = max(
                (delays[n] + STAGGER for n, other in done if route & other), default=0.0
            )
            done.append((npc, route))
        return delays

    def _place(self, moment, animate):
        moves = []
        for npc, where in moment.targets.items():
            c = self.chars.get(npc)
            if c is None or where not in CHARACTER_HOUSE_POSITIONS[c.role]:
                continue
            if c.in_house[0] and c.in_house[1] == where:
                continue
            if animate and c.in_house[0]:
                moves.append((npc, where))
            else:
                c.teleport(where)
        for npc, delay in self._stagger(moves).items():
            dest = moment.targets[npc]
            if delay <= 0:
                self.chars[npc].move_to(dest)
            else:
                self.pending.append([delay, npc, dest])  # waits in their building

    def _apply_markers(self):
        """Poses and markers show once the villager has arrived; "walk" shows on the way.
        Only a villager with nothing to do strolls."""
        moment = self.moment
        waiting = {npc for _, npc, _ in self.pending}
        talking = {n for c in moment.conversations for n in c.participants}
        for npc, c in self.chars.items():
            marker = moment.markers.get(npc)
            on_the_way = c.moving or npc in waiting
            c.pose = None if on_the_way else moment.poses.get(npc)
            if on_the_way:
                c.marker = "walk" if marker == "walk" else None
            else:
                c.marker = marker
            idle = c.pose is None and marker in (None, "walk") and npc not in talking
            c.stroll = idle and not on_the_way

    def goto(self, idx, animate):
        if self.idx >= 0:
            self._snap()
        for c in self.characters:
            c.stop_stroll()
        steps = self.story.steps
        new_moment = self.idx < 0 or steps[self.idx].moment != steps[idx].moment
        self.idx = idx
        self.summary = None
        if new_moment:
            self._place(self.moment, animate)

        for c in self.characters:
            c.speech = None
            if not c.moving:
                c.facing = (0, False)
        line = self.line
        if line is not None and line.speaker in self.chars:
            speaker = self.chars[line.speaker]
            speaker.say("…", line.kind, None, line.emotion)
            listener = self.chars.get(line.target)
            if listener is not None and not (speaker.moving or listener.moving):
                speaker.face(listener)
                listener.face(speaker)
        self._apply_markers()
        self.hold = self._hold()

    def _hold(self):
        step = self.step
        if step.kind == "line":
            return reading_time(self.line.text)
        if step.kind == "recap":
            _, changes = self.story.recap_of(step)
            return reading_time(" ".join(c.note for c in changes))
        texts = list(self.moment.banners)
        if self.idx == 0:
            texts += self.story.facts
        return max(HOLD_TICK, reading_time(" ".join(texts))) if texts else HOLD_TICK

    def forward(self):
        if self.idx + 1 < len(self.story.steps):
            self.goto(self.idx + 1, animate=True)
        if self.idx + 1 >= len(self.story.steps):
            self.auto = False

    def back(self):
        if self.idx > 0:
            self.goto(self.idx - 1, animate=False)

    def step_by(self, direction):
        self.forward() if direction > 0 else self.back()

    def skip(self):
        """To the last line of the conversation, with its summary shown instead of the line;
        past the whole end of the day on a recap step."""
        if self.step.kind == "recap":
            steps, moment = self.story.steps, self.step.moment
            after = next((i for i in range(self.idx, len(steps)) if steps[i].moment != moment), None)
            self.goto(after if after is not None else len(steps) - 1, animate=True)
            return
        if self.step.kind != "line":
            return
        end = self.story.conversation_end(self.idx)
        if end != self.idx:
            self.goto(end, animate=True)
        self.summary = self.conversation.summary

    def update(self, dt, advance=True):
        """Every frame (dt already sped up). advance=False: auto mode waits."""
        for p in self.pending:
            p[0] -= dt
            if p[0] <= 0:
                self.chars[p[1]].move_to(p[2])
        self.pending = [p for p in self.pending if p[0] > 0]
        self._apply_markers()

        if advance and self.auto and not self.walking():
            self.hold -= dt
            if self.hold <= 0:
                self.forward()

    # ------------------------------------------------------------ drawing

    def lit_buildings(self):
        """Buildings with someone inside, in the evening and at night."""
        if self.moment.period not in LIT:
            return set()
        return {c.in_house[1] for c in self.characters if c.in_house[0] and c.in_house[1] in HOUSE_EXITS}

    def draw_filter(self, screen, camera=None):
        tint = pygame.Surface(screen.get_size())
        tint.fill(PERIOD_TINT.get(self.moment.period, (255, 255, 255)))
        screen.blit(tint, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        if camera is None:
            return
        radius = max(4, round(GLOW_RADIUS * camera.zoom))
        glow = _glow(radius)
        for place in self.lit_buildings():
            x, y = HOUSE_EXITS[place]
            sx, sy = camera.world_to_screen((x, y - 30))
            screen.blit(glow, glow.get_rect(center=(round(sx), round(sy))), special_flags=pygame.BLEND_RGB_ADD)


_glows = {}


def _glow(radius):
    """A warm disc fading to nothing, to add over a window."""
    if radius not in _glows:
        surface = pygame.Surface((2 * radius, 2 * radius))
        for r in range(radius, 0, -2):
            k = 1 - r / radius
            pygame.draw.circle(surface, tuple(round(c * k) for c in GLOW), (radius, radius), r)
        _glows[radius] = surface
    return _glows[radius]
