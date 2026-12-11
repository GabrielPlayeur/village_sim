"""Draft action poses for the 16 px villager. Two layers: body (tinted per role) and props (own colours)."""
import sys
import pygame

OUT = sys.argv[1]
W, H = 26, 26          # canvas of one frame
OX, OY = 7, 10          # where the 12x16 character's top-left sits

BODY = {"A": (47, 37, 34), "B": (185, 179, 161), "C": (250, 243, 232), "D": (231, 213, 198), "E": (209, 157, 167)}
PROP = {"h": (150, 150, 165), "H": (80, 80, 95), "W": (120, 75, 40), "w": (160, 105, 60),
        "k": (95, 95, 110), "K": (55, 55, 65), "y": (255, 225, 80), "Y": (255, 160, 40),
        "z": (235, 240, 255), "Z": (90, 100, 150), "n": (40, 40, 60), "t": (175, 120, 70), "T": (110, 70, 40),
        "f": (255, 255, 255), "r": (200, 70, 75), "R": (130, 40, 50), "q": (230, 230, 240), "Q": (90, 90, 110),
        "b": (110, 150, 220), "o": (60, 50, 45)}

HEAD = {
    "open": ["...AAAAAA...", "..ABCCCCBA..", ".ABCCCCCCBA.", ".ACCCCCCCCA.", ".ACCCCCCCCA.",
             "ABCCACCACCBA", "ABCCADDACCBA", ".ACEECCEECA.", "..ACCCCCCA.."],
    "closed": ["...AAAAAA...", "..ABCCCCBA..", ".ABCCCCCCBA.", ".ACCCCCCCCA.", ".ACCCCCCCCA.",
               "ABCCCCCCCCBA", "ABCAACCAACBA", ".ACEECCEECA.", "..ACCCCCCA.."],
    "up": ["...AAAAAA...", "..ABCCCCBA..", ".ABCCCCCCBA.", ".ACCCCCCCCA.", ".ACCACCACCA.",
           "ABCCACCACCBA", "ABCCCDDCCCBA", ".ACEECCEECA.", "..ACCCCCCA.."],
}
TORSO = ["...ABBBBA...", "..ACCCCCCA..", "..ABCCCCBA..", "..ABCCCCBA..", "..ABCCCCBA..",
         "..ABBAABBA..", "..ACCAACCA.."]
L_DOWN = (0, 11, [".AC", "ACC", "ACC", ".AA"])
R_DOWN = (9, 11, ["CA.", "CCA", "CCA", "AA."])
R_UP = (9, 5, ["..AA", ".ACA", ".ACA", ".ACA", "ACA.", "CA..", "BA.."])         # hand above the shoulder
R_CHIN = (8, 7, ["..AA", ".ACCA", "ACCA.", "CCA..", "CA...", "BA..."])           # hand at the chin
R_OUT = (9, 11, ["CCCCA", "AAAAA"])                                              # arm stretched to the right
L_UP = (-1, 5, ["AA..", "ACA.", "ACA.", "ACA.", ".ACA", "..AC", "..AB"])
L_TABLE = (0, 12, [".AC", "ACC", "AA."])
R_TABLE = (9, 12, ["CA.", "CCA", ".AA"])


def put(surf, x, y, rows, pal):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch in pal:
                surf.set_at((x + i, y + j), pal[ch])


def layer(parts, pal):
    s = pygame.Surface((W, H), pygame.SRCALPHA)
    for x, y, rows in parts:
        put(s, x, y, rows, pal)
    return s


def frame(head="open", arms=(L_DOWN, R_DOWN), dy=0, props=(), front=(), hands=(), torso=TORSO, extra=()):
    """Ordered layers [(surface, tinted)]: props behind, body, props in front, hands over them."""
    body = [(OX, OY + dy, HEAD[head]), (OX, OY + 9 + dy, torso)] + [(OX + ax, OY + ay + dy, r) for ax, ay, r in arms]
    body += [(OX + x, OY + y + dy, r) for x, y, r in extra]
    return [(layer(props, PROP), False), (layer(body, BODY), True), (layer(front, PROP), False),
            (layer([(OX + x, OY + y + dy, r) for x, y, r in hands], BODY), True)]


ANVIL = (17, 21, ["KKKKKKK", ".KkkkK.", "..KkK..", ".KKKKK."])
HAMMER_UP = (16, 8, ["HhhhH", "HhhhH", "..W..", "..W..", "..W.."])
HAMMER_HIGH = (16, 6, ["HhhhH", "HhhhH", "..W..", "..W..", "..W..", "..W.."])
HAMMER_HIT = (19, 18, ["..W", "HhhH", "HhhH"])
SPARK = (16, 15, ["y...Y", ".y.y.", "Y...y"])
CTABLE = (2, 21, ["TTTTTTTTTTTTTTTTTTTTT", "ttttttttttttttttttttt", ".T.................T.", ".T.................T.", ".T.................T."])
DOUGH = (16, 18, [".QQQQ.", "QqqqqQ", "QqqqqQ"])
DOUGH2 = (15, 19, [".QQQQQ.", "QqqqqqQ"])
FLOUR = (16, 15, ["f...f.", "..f..f"])
HANDS_UP = (8, 9, ["AA....AA", "ACA..ACA"])
HANDS_DOWN = (9, 10, ["AA...AA", "CA...AC"])
SEAT = (5, 23, ["TTTTTTTTTTTTTTTT", "tttttttttttttttt", ".T............T."])


def sit(head, dy):
    """Front view, sitting on a stool: the torso stops at the hips, the feet hang in front of the seat."""
    feet = (0, 14 - dy - 1, ["..ACCAACCA..", "..AAAAAAAA.."])
    return frame(head=head, dy=dy + 1, torso=TORSO[:4], front=[SEAT],
                 arms=((0, 11, [".AC", "ACC", "AA."]), (9, 11, ["CA.", "CCA", ".AA"])), hands=[feet])


def sleeping(zs):
    """Head on the pillow, the body under a blanket."""
    bed = layer([BED, PILLOW] + zs, PROP)
    head = layer([(1, 7, HEAD["closed"])], BODY)
    blanket = layer([(9, 12, [".AAAAAAAAAAAAAA.", "AbbbbbbbbbbbbbbA", "AbbbbbbbbbbbbbbA", "AbbbbbbbbbbbbbbA",
                               "AbbbbbbbbbbbbbbA"])], {**PROP, "A": (47, 37, 34)})
    return [(bed, False), (head, True), (blanket, False)]
BED = (0, 16, ["RRRRRRRRRRRRRRRRRRRRRRRR", "rrrrrrrrrrrrrrrrrrrrrrrr", "rrrrrrrrrrrrrrrrrrrrrrrr",
               "RRRRRRRRRRRRRRRRRRRRRRRR", "TTTTTTTTTTTTTTTTTTTTTTTT", "T......................T"])
PILLOW = (0, 13, ["qqqqqq", "qqqqqq", "QQQQQQ"])


def z(x, y, big=False):
    return (x, y, ["ZZZZZ", "zzzzZ", "..zZ.", ".zZ..", "Zzzzz", "ZZZZZ"] if big else ["ZZZZ", "zzzZ", ".zZ.", "zzzz"])


def dots(n):
    rows = ["f.f.f"[: 2 * n - 1]]
    return (19, 8, rows)


CLOUD = (16, 3, [".ffff.", "ffffff", "fnfnff", "ffffff", ".ffff.", "f....."])
NOTE = lambda x, y: (x, y, [".nn", ".nn", ".n.", "nn.", "nn."])


POSES = {
    "work": [frame(arms=(L_DOWN, R_UP), props=[ANVIL, HAMMER_UP]),
             frame(arms=(L_DOWN, R_UP), dy=-1, props=[ANVIL, HAMMER_HIGH]),
             frame(arms=(L_DOWN, R_OUT), props=[ANVIL, HAMMER_HIT, SPARK]),
             frame(arms=(L_DOWN, R_OUT), props=[ANVIL, HAMMER_HIT])],
    "craft": [frame(arms=(), front=[CTABLE, DOUGH], hands=[HANDS_UP]),
              frame(arms=(), front=[CTABLE, DOUGH2, FLOUR], hands=[HANDS_DOWN]),
              frame(arms=(), front=[CTABLE, DOUGH], hands=[HANDS_UP]),
              frame(arms=(), front=[CTABLE, DOUGH2], hands=[HANDS_DOWN])],
    "rest": [sit("closed", 0), sit("closed", 1), sit("closed", 0), sit("open", 0)],
    "think": [frame(head="up", arms=(L_DOWN, R_CHIN)),
              frame(head="up", arms=(L_DOWN, R_CHIN), props=[dots(1)]),
              frame(head="up", arms=(L_DOWN, R_CHIN), props=[dots(2)]),
              frame(head="up", arms=(L_DOWN, R_CHIN), props=[CLOUD])],
    "leisure": [frame(props=[NOTE(20, 11)]), frame(arms=(L_UP, R_UP), dy=-2, props=[NOTE(21, 8)]),
                frame(props=[NOTE(1, 10)]), frame(arms=(L_UP, R_UP), dy=-2, props=[NOTE(0, 7)])],
    "sleep": [sleeping([z(17, 9)]), sleeping([z(17, 9), z(20, 4, True)]),
              sleeping([z(20, 4, True)]), sleeping([])],
}

TINTS = {"guard": (130, 150, 205), "baker": (225, 185, 110), "farmer": (130, 190, 120), "villager": (180, 150, 200)}


def render(layers, tint):
    out = pygame.Surface((W, H), pygame.SRCALPHA)
    for surf, tinted in layers:
        if tinted:
            surf = surf.copy()
            surf.fill((*tint, 255), special_flags=pygame.BLEND_RGBA_MULT)
        out.blit(surf, (0, 0))
    return out


S = 6
pygame.init()
font = pygame.font.Font(None, 30)
rows = list(POSES.items())
sheet = pygame.Surface((180 + 4 * len(TINTS) * (W * S + 6), len(rows) * (H * S + 12) + 50))
sheet.fill((96, 150, 84))
for ri, (name, frames) in enumerate(rows):
    y = 50 + ri * (H * S + 12)
    sheet.blit(font.render(name, True, (255, 255, 255)), (10, y + H * S // 2 - 10))
    for ti, (role, tint) in enumerate(TINTS.items()):
        for fi, layers in enumerate(frames):
            x = 180 + (ti * 4 + fi) * (W * S + 6)
            sheet.blit(pygame.transform.scale_by(render(layers, tint), S), (x, y))
for ti, role in enumerate(TINTS):
    sheet.blit(font.render(f"{role} (frames 1-4)", True, (255, 255, 255)), (180 + ti * 4 * (W * S + 6), 15))
pygame.image.save(sheet, OUT)

# animated preview: every pose side by side for two roles, 4 frames at 4 fps
try:
    from PIL import Image
except ImportError:
    Image = None
if Image:
    S2 = 8
    frames = []
    for fi in range(4):
        canvas = pygame.Surface((len(POSES) * (W * S2 + 10) + 10, 2 * (H * S2 + 10) + 10))
        canvas.fill((96, 150, 84))
        for ri, role in enumerate(["guard", "baker"]):
            for pi, (name, fr) in enumerate(POSES.items()):
                canvas.blit(pygame.transform.scale_by(render(fr[fi], TINTS[role]), S2),
                            (10 + pi * (W * S2 + 10), 10 + ri * (H * S2 + 10)))
        frames.append(Image.frombytes("RGB", canvas.get_size(), pygame.image.tobytes(canvas, "RGB")))
    frames[0].save(OUT.replace(".png", ".gif"), save_all=True, append_images=frames[1:], duration=250, loop=0)
    print("gif ok")
