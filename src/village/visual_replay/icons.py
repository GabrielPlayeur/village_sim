"""The small icons shown above a villager: what they are doing this tick.

Some are cut from the map's tileset (hammer, speech bubble, "!", "?"); the others are drawn
here, 16x16 in the same outlined pixel style. All are scaled x2.
"""

from pathlib import Path

import pygame

TILESET = Path(__file__).resolve().parents[3] / "assets" / "Map" / "spr_tileset_sunnysideworld_16px.png"
MARKERS = (
    "work", "craft", "rest", "think", "leisure", "sleep",
    "walk", "talk", "duty", "noticed",
)

# top-left corner of the 16x16 tile in the tileset
FROM_TILESET = {
    "work": (672, 736),  # hammer
    "talk": (720, 752),  # speech bubble
    "duty": (720, 720),  # "!"
    "noticed": (720, 736),  # "?"
}

COLOURS = {
    "o": (38, 36, 56),
    "w": (242, 242, 248),
    "g": (190, 192, 208),
    "b": (150, 172, 240),
    "y": (250, 210, 80),
    "t": (220, 170, 112),
    "N": (120, 74, 44),
    "n": (150, 98, 60),
    "s": (244, 196, 166),
    "S": (208, 142, 122),
}

DRAWN = {
    "think": [
        "................",
        "................",
        "....oooo.oooo...",
        "...owwwwowwwwo..",
        "..owwwwwwwwwwwo.",
        ".owwwwwwwwwwwwwo",
        ".owwoowwoowwoowo",
        ".owwoowwoowwoowo",
        ".owwwwwwwwwwwwwo",
        "..owwwwwwwwwwwo.",
        "...oooowwwoooo..",
        "......owwo......",
        ".....oooo.......",
        "...oo...........",
        "..owwo..........",
        "...oo...........",
    ],
    "walk": [
        "................",
        "......oooooo....",
        "......onnnno....",
        "......onnnno....",
        "......onnnno....",
        "......onnnno....",
        "......onnnno....",
        "......onnnnoooo.",
        ".ggg.onnnnnnnnoo",
        ".....onnnnnnnnno",
        "..gggonnnnnnnnno",
        ".....oNNNNNNNNNo",
        ".ggg..ooooooooo.",
        "................",
        "................",
        "................",
    ],
    "sleep": [
        "................",
        "..oooooooooooo..",
        "..obbbbbbbbbbo..",
        "..oooooooobbbo..",
        ".......oobbbo...",
        "......obbboo....",
        ".....obbbo......",
        "....obbbo.......",
        "...obbbo........",
        "..obbboooooooo..",
        "..obbbbbbbbbbo..",
        "..oooooooooooo..",
        "................",
        "................",
        "................",
        "................",
    ],
    "leisure": [
        "................",
        "......oooooooo..",
        "......oyyyyyyo..",
        "......oyoooooyo.",
        "......oyo...oyo.",
        "......oyo...oyo.",
        "......oyo...oyo.",
        "......oyo...oyo.",
        "...oooyyo.oooyo.",
        "..oyyyyyo.oyyyo.",
        ".oyyyyyyooyyyyo.",
        ".oyyyyyo.oyyyyo.",
        "..ooooo..oyyyo..",
        "..........ooo...",
        "................",
        "................",
    ],
    "rest": [
        "................",
        "....g..g..g.....",
        "...g..g..g......",
        "....g..g..g.....",
        "...g..g..g......",
        "..oooooooooo....",
        "..onnnnnnnnoooo.",
        "..owwwwwwwwoo.o.",
        "..owwwwwwwwo..o.",
        "..owwwwwwwwoooo.",
        "..owwwwwwwwo....",
        "...owwwwwwo.....",
        "....oooooo......",
        ".oooooooooooooo.",
        "..oggggggggggo..",
        "...oooooooooo...",
    ],
    "craft": [
        "................",
        "..oo............",
        ".oNNo...........",
        ".oNNNo..........",
        "..oNNoo.........",
        "...ootto........",
        "....otttto......",
        ".....otttto.....",
        "......otttto....",
        ".......otttto...",
        "........ottttoo.",
        ".........ootNNo.",
        "...........oNNNo",
        "............oNNo",
        ".............oo.",
        "................",
    ],
}

_icons = {}
_tileset = None


def _draw(rows):
    surface = pygame.Surface((16, 16), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in COLOURS:
                surface.set_at((x, y), COLOURS[ch])
    return surface


def _cut(corner):
    global _tileset
    if _tileset is None:
        _tileset = pygame.image.load(str(TILESET))
    return _tileset.subsurface((*corner, 16, 16)).copy()


def icon(name):
    """The 32x32 icon of a marker."""
    if name not in _icons:
        small = _cut(FROM_TILESET[name]) if name in FROM_TILESET else _draw(DRAWN[name])
        _icons[name] = pygame.transform.scale_by(small, 2)
    return _icons[name]
