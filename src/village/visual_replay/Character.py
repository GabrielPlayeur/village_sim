import random

import pygame
import icons
import poses
from speech import Speech
from animation import N_FRAMES, direction_to_row

IDLE_FPS = 6
POSE_FPS = 4
STROLL_SPEED = 40  # world pixels a second
STROLL_PAUSE = (3.0, 8.0)  # seconds standing between two strolls
FREE = 12  # a spot is free if nobody stands this close to it

CHARACTER_HOUSE_POSITIONS = {
    "guard": {"house_1": (550, 1130), "house_2" : (750, 1170), "house_3" : (1047, 1182), "farm" : (490, 690), "tavern" : (800, 690), "bakery" : (1150, 700), "guard_post" : (790, 295)},
    "tavern_keeper": {"house_1": (475, 1180), "house_2" : (777, 1155), "house_3" : (1032, 1162), "farm" : (460, 700), "tavern" : (840, 670), "bakery" : (1195, 704), "guard_post" : (760, 315)},
    "farmer": {"house_1": (515, 1175), "house_2" : (803, 1175), "house_3" : (1040, 1120), "farm" : (435, 705), "tavern" : (815, 640), "bakery" : (1125, 720), "guard_post" : (758, 345)},
    "baker": {"house_1": (455, 1165), "house_2" : (835, 1228), "house_3" : (1130, 1145), "farm" : (405, 703), "tavern" : (760, 730), "bakery" : (1100, 700), "guard_post" : (765, 383)},
    "apprentice": {"house_1": (495, 1145), "house_2" : (795, 1200), "house_3" : (1092, 1180), "farm" : (393, 663), "tavern" : (775, 650), "bakery" : (1100, 665), "guard_post" : (800, 320)},
    "villager_1": {"house_1": (493, 1105), "house_2" : (768, 1198), "house_3" : (1065, 1132), "farm" : (409, 635), "tavern" : (750, 660), "bakery" : (1180, 665), "guard_post" : (835, 340)},
    "villager_2": {"house_1": (455, 1135), "house_2" : (815, 1245), "house_3" : (1085, 1105), "farm" : (445, 643), "tavern" : (827, 710), "bakery" : (1162, 630), "guard_post" : (805, 365)},
    "villager_3": {"house_1": (535, 1115), "house_2" : (770, 1235), "house_3" : (1120, 1115), "farm" : (485, 635), "tavern" : (810, 750), "bakery" : (1130, 625), "guard_post" : (823, 382)}
}

# (R, G, B) tints multiplied over the white/beige sprite
ROLE_TINTS = {
    "guard":      (130, 150, 205),  # steel blue: army, authority
    "tavern_keeper":  (200, 100, 105),  # burgundy: tavern, wine
    "baker":      (225, 185, 110),  # golden brown: bread crust
    "apprentice": (250, 225, 160),  # light gold: same family as the baker
    "farmer":     (130, 190, 120),  # green: fields
    "villager_1": (180, 150, 200),  # lavender
    "villager_2": (120, 185, 185),  # teal
    "villager_3": (185, 155, 125),  # taupe / earth
}

HOUSE_EXITS = {
    "guard_post" : (792,405),
    "tavern" : (793,772),
    "farm" : (441,738),
    "bakery" : (1145,740),
    "house_1" : (504,1049),
    "house_2" : (793,1113),
    "house_3" : (1080,1049),
}

ITINERARIES = {
    ("house_1","tavern") : [pygame.Vector2(504,960),pygame.Vector2(793,960)],
    ("house_1", "house_2") : [pygame.Vector2(504,960),pygame.Vector2(793,960)],
    ("house_1", "house_3") : [pygame.Vector2(504,1049),pygame.Vector2(504,960),pygame.Vector2(1080,960)],
    ("house_2", "house_3") : [pygame.Vector2(793,960),pygame.Vector2(1080,960)],
    ("house_2","tavern") : [],
    ("house_3","tavern") : [pygame.Vector2(1080,960),pygame.Vector2(793,960)],
    ("bakery","tavern") : [pygame.Vector2(1145,785),pygame.Vector2(1040,785),pygame.Vector2(1040,705),
                            pygame.Vector2(870,705), pygame.Vector2(867,790), pygame.Vector2(793,790)],
    ("guard_post","tavern") : [pygame.Vector2(793,620),pygame.Vector2(867,620),pygame.Vector2(867,790), pygame.Vector2(793,790)],
    ("farm","tavern") : [ pygame.Vector2(441,785),pygame.Vector2(549,785),pygame.Vector2(549,705), pygame.Vector2(719,705),
                          pygame.Vector2(719,790), pygame.Vector2(793,790)],
    ("bakery", "guard_post") : [pygame.Vector2(1145,785), pygame.Vector2(1040,785), pygame.Vector2(1040,705),
                                pygame.Vector2(867,705), pygame.Vector2(867,620), pygame.Vector2(793,620)],
    ("farm", "guard_post")   : [pygame.Vector2(441,785), pygame.Vector2(549,785), pygame.Vector2(549,705),
                                pygame.Vector2(719,705), pygame.Vector2(719,620), pygame.Vector2(793,620)],
}

HOUSES = ["house_1", "house_2", "house_3"]


def direction_to_point(start: pygame.Vector2, end: pygame.Vector2) -> pygame.Vector2:
    """Unit vector from start to end, or (0, 0) when already there."""
    d = end - start
    return d.normalize() if d.length_squared() > 0 else pygame.Vector2()
    

class Character:
    def __init__(self, name, role, walk_animations, pos, fps=8, idle_animations=None):
        self.name = name
        self.role = role
        self.anims = walk_animations
        self.idle = idle_animations
        self.pose = None  # work, craft, rest, think, leisure or sleep: set by the replay
        self.clock = 0.0  # time for the idle and pose animations
        self.stroll = False  # may wander inside the building: set by the replay
        self.wandering = False  # on the way to another spot of the building
        self.stroll_to = None
        self.stroll_wait = random.uniform(*STROLL_PAUSE)
        self.crowd = []  # the other villagers, to find a free spot
        self.pos = pygame.Vector2(pos)   # position of the FEET, in world coordinates
        self.speed = 180                  # pixels world per second
        self.fps = fps
        self.timer = 0.0
        self._frames_cache = {}
        self.moving = False
        self.facing = (0, False) 
        self.in_house = (False, "")  # (True, house_name) if character is inside a house, (False, None) otherwise
        self.direction = pygame.Vector2(0,0) # Direction Left/Right , Up/Down (left = -1, up = -1)
        self.itinerary = [[], -1, ""] # List of points to move to and index of current point
        self.speech = None
        self.marker = None  # icon name above the head: set by the replay
        self.color = ROLE_TINTS[role]

    def update(self, dt, still=False):
        """still: the replay is paused; no breathing, no strolling, but a walk goes on."""
        if not still:
            self.clock += dt
        if self.stroll and self.in_house[0] and not self.itinerary[0]:
            if not still:
                self._stroll(dt)
            return
        if self.itinerary[0]:
            if self.has_reached_point(dt, self.itinerary[0][self.itinerary[1]]):
                self.pos = self.itinerary[0][self.itinerary[1]].copy()
                self.update_itinerary()
        
        if self.itinerary[0]:    
            self.direction = direction_to_point(self.pos, self.itinerary[0][self.itinerary[1]])


        self.moving = self.direction.length_squared() > 0
        if self.moving:
            self.facing = direction_to_row(self.direction)
            self.pos += self.direction.normalize() * self.speed * dt
            self.timer += dt
            
        else:
            self.timer = 0.0

    @property
    def image(self):
        """The pose if there is one, else breathing when standing, else walking."""
        tint = ROLE_TINTS[self.role]
        if self.pose and not self.moving:
            return poses.frames(self.pose, tint)[int(self.clock * POSE_FPS) % N_FRAMES]
        if self.idle and not (self.moving or self.wandering):
            idx = int(self.clock * IDLE_FPS) % N_FRAMES
            sheet, base = "idle", self.idle[self.facing][idx]
        else:
            idx = int(self.timer * self.fps) % N_FRAMES
            sheet, base = "walk", self.anims[self.facing][idx]
        key = (sheet, self.facing, idx, tint)
        if key not in self._frames_cache:
            img = base.copy()
            if ROLE_TINTS[self.role]:
                img.fill((*ROLE_TINTS[self.role], 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._frames_cache[key] = img
        return self._frames_cache[key]

    # ------------------------------------------------------------ life in the building

    def face(self, other):
        """Turn towards another villager."""
        d = other.pos - self.pos
        if d.length_squared() > 0:
            self.facing = direction_to_row(d)

    def spot(self):
        """Where this villager stands in the building they are in."""
        return pygame.Vector2(CHARACTER_HOUSE_POSITIONS[self.role][self.in_house[1]])

    def _free_spots(self):
        place = self.in_house[1]
        spots = {tuple(p[place]) for p in CHARACTER_HOUSE_POSITIONS.values() if place in p}
        others = [c.pos for c in self.crowd if c is not self]
        return [
            pygame.Vector2(s)
            for s in sorted(spots)
            if (pygame.Vector2(s) - self.pos).length() > 1
            and all((pygame.Vector2(s) - o).length() > FREE for o in others)
        ]

    def _stroll(self, dt):
        if self.stroll_to is None:
            self.stroll_wait -= dt
            if self.stroll_wait > 0:
                return
            spots = self._free_spots()
            self.stroll_wait = random.uniform(*STROLL_PAUSE)
            if not spots:
                return
            self.stroll_to = random.choice(spots)
            self.wandering = True
        to_go = self.stroll_to - self.pos
        step = STROLL_SPEED * dt
        self.timer += dt
        if to_go.length() <= step:
            self.pos = self.stroll_to.copy()
            self.stroll_to = None
            self.wandering = False
            self.timer = 0.0
        else:
            self.facing = direction_to_row(to_go)
            self.pos += to_go.normalize() * step

    def stop_stroll(self):
        """Back on their own spot, standing."""
        self.stroll_to = None
        self.wandering = False
        self.stroll_wait = random.uniform(*STROLL_PAUSE)
        if self.in_house[0] and not self.itinerary[0]:
            self.pos = self.spot()

    def portrait(self):
        """The villager standing, facing us, tinted: for the dialogue box."""
        sheet = self.idle or self.anims
        image = sheet[(0, False)][0].copy()
        image.fill((*ROLE_TINTS[self.role], 255), special_flags=pygame.BLEND_RGBA_MULT)
        return image

    def draw(self, screen, camera):
        img = pygame.transform.scale_by(self.image, camera.zoom)
        sx, sy = camera.world_to_screen(self.pos)
        # anchored by the bottom centre: the feet
        screen.blit(img, img.get_rect(midbottom=(round(sx), round(sy))))
        game_font = pygame.font.Font(None, round(18 - (0.05*camera.zoom)))
        name_label = game_font.render(self.name, True, (255, 255, 255))
        screen.blit(name_label, name_label.get_rect(midbottom=(round(sx), round(sy) - img.get_height() + 30*camera.zoom)))

    def hitbox(self, camera):
        """The rectangle of the body on screen, a bit wider so it is easy to click."""
        img = pygame.transform.scale_by(self.image, camera.zoom)
        sx, sy = camera.world_to_screen(self.pos)
        frame = img.get_rect(midbottom=(round(sx), round(sy)))
        return img.get_bounding_rect().move(frame.topleft).inflate(10, 10)

    def enter_house(self, house_name):
        if house_name not in CHARACTER_HOUSE_POSITIONS[self.role]:
            print(f"House '{house_name}' not found for character '{self.name}'.")
            return


        if self.in_house[0]:
            print(f"Character '{self.name}' already in house : '{self.in_house[1]}'.")
            return
        
        self.in_house = (True, house_name)
        self.direction = pygame.Vector2()
        self.pos = pygame.Vector2(CHARACTER_HOUSE_POSITIONS[self.role][house_name])
        self.facing = (0, False)

    def exit_house(self, house_name):
        if house_name not in HOUSE_EXITS:
            print(f"House : '{house_name}' not found.")
            return

        if self.in_house[1] != house_name:
            print(f"Character '{self.name}' not in house : '{house_name}'.")
            return
        self.in_house = (False, "")
        self.pos = pygame.Vector2(HOUSE_EXITS[house_name])


    def move_to(self, house_name):
        if house_name not in HOUSE_EXITS:
            print(f"House : '{house_name}' not found.")
            return

        if not self.in_house[0]:
            print(f"Character '{self.name}' not in any house.")
            return

        if self.in_house[1] == house_name:
            print(f"Character '{self.name}' already in house '{house_name}'.")
            return


        self.itinerary = self.build_itinerary(house_name=house_name)
        

        self.exit_house(self.in_house[1])

    def has_reached_point(self,dt, point : pygame.Vector2) -> bool:
        to_target = point - self.pos
        if to_target.length() <= self.speed * dt or self.pos == point:
            return True
        return False

    def update_itinerary(self):
        if self.itinerary[1] +1 >= len(self.itinerary[0]):
            self.enter_house(self.itinerary[2])
            self.itinerary = [[],-1,""]
            return

        self.itinerary[1] +=1

    def build_itinerary(self, house_name):
        start = self.in_house[1]

        if (start, house_name) in ITINERARIES:            # route directe
            route = ITINERARIES[(start, house_name)]
        elif (house_name, start) in ITINERARIES:          # route existante dans l'autre sens
            route = ITINERARIES[(house_name, start)][::-1]
        else:                                             # sinon, on passe par la taverne
            route = ITINERARIES[(start, "tavern")] + ITINERARIES[(house_name, "tavern")][::-1]

        path = [pygame.Vector2(HOUSE_EXITS[start])]
        path += [pygame.Vector2(p) for p in route]
        path.append(pygame.Vector2(HOUSE_EXITS[house_name]))
        return [path, 0, house_name]

    def say(self, text, kind="talk", target=None, emotion=None):
        self.speech = Speech(text, kind, target, emotion)

    def teleport(self, house_name):
        """Put the character in a place at once (cancels a walk)."""
        self.itinerary = [[], -1, ""]
        self.direction = pygame.Vector2()
        self.moving = False
        self.in_house = (True, house_name)
        self.pos = pygame.Vector2(CHARACTER_HOUSE_POSITIONS[self.role][house_name])
        self.facing = (0, False)
        self.stroll_to = None
        self.wandering = False

    def _blit_bubble(self, bubble, screen, camera):
        sx, sy = camera.world_to_screen(self.pos)
        top = sy - 18 * camera.zoom - 16          # above the head and the name
        rect = bubble.surface.get_rect(midbottom=(round(sx), round(top)))
        rect.clamp_ip(screen.get_rect())
        screen.blit(bubble.surface, rect)

    def marker_rect(self, camera):
        """Where the marker is on screen: above the head and the name; None without one."""
        if not self.marker:
            return None
        img = pygame.transform.scale_by(self.image, camera.zoom)
        sx, sy = camera.world_to_screen(self.pos)
        frame = img.get_rect(midbottom=(round(sx), round(sy)))
        body_top = frame.top + img.get_bounding_rect().top
        name_top = round(sy) - img.get_height() + 30 * camera.zoom - 14
        rect = pygame.Rect(0, 0, 36, 36)
        rect.midbottom = (round(sx), round(min(body_top, name_top)) - 2)
        return rect

    def draw_marker(self, screen, camera):
        """First pass: the action icon (only "walk" shows while walking; speech goes over it)."""
        if not self.marker or self.speech or (self.moving and self.marker != "walk"):
            return
        rect = self.marker_rect(camera)
        frame = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(frame, (250, 246, 232, 235), frame.get_rect(), border_radius=8)
        pygame.draw.rect(frame, (38, 36, 56), frame.get_rect(), 2, border_radius=8)
        screen.blit(frame, rect)
        image = icons.icon(self.marker)
        screen.blit(image, image.get_rect(center=rect.center))

    def draw_speech(self, screen, camera):
        """Second pass: speech bubbles, drawn after every status."""
        if self.speech:
            self._blit_bubble(self.speech, screen, camera)