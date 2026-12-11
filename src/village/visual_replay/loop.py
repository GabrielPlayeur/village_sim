import sys
from pathlib import Path

import pygame
import pytmx

from Camera import Camera
from animation import load_sheet
from replay import Replay
from controls import ArrowButton
from dialogue import MessageLog
from replay import Replay


# base_map.py est dans src/village/visual_replay/ → la racine du projet est 3 niveaux plus haut
ROOT = Path(__file__).resolve().parents[3]
MAP_PATH = ROOT / "assets" / "Map" / "map.tmx"
CHARACTER_DIR = ROOT / "assets" / "Character"
USAGE = "usage: python src/village/visual_replay/loop.py <dossier du run>"


def events_path(args):
    """Le events.jsonl désigné en ligne de commande (dossier du run ou fichier)."""
    if len(args) == 1:
        path = Path(args[0])
        if path.is_dir():
            path = path / "events.jsonl"
        if path.is_file():
            return path
    sys.exit(USAGE)


EVENTS_PATH = events_path(sys.argv[1:])

pygame.init()
screen = pygame.display.set_mode((1200, 900))
pygame.display.set_caption("Village Sim")
clock = pygame.time.Clock()

tmx = pytmx.load_pygame(str(MAP_PATH))
TW, TH = tmx.tilewidth, tmx.tileheight

# --- Pré-rendu de toute la carte sur une seule surface ---
map_surface = pygame.Surface((tmx.width * TW, tmx.height * TH), pygame.SRCALPHA)
drawn = 0
for layer in tmx.visible_layers:
    if isinstance(layer, pytmx.TiledTileLayer):
        for x, y, image in layer.tiles():
            if image:
                # ancrage en bas à gauche, comme dans Tiled (utile pour les tuiles Bakery)
                px = x * TW
                py = y * TH + TH - image.get_height()
                map_surface.blit(image, (px, py))
                drawn += 1
print(f"{drawn} tuiles dessinées, carte : {map_surface.get_size()}")

camera = Camera(screen.get_size(), map_surface.get_size())
SPEED = 400  # pixels écran par seconde
dragging = False


IDLE_ANIMATIONS = load_sheet(CHARACTER_DIR / "Idle" / "16x16 Idle-Sheet.png")

WALK_ANIMATIONS = load_sheet(CHARACTER_DIR / "Walk" / "16x16 Walk-Sheet.png")
log = MessageLog()
replay = Replay(EVENTS_PATH, WALK_ANIMATIONS, log)
characters = replay.characters

W, H = screen.get_size()
buttons = [ArrowButton((W // 2 - 36, 40), -1), ArrowButton((W // 2 + 36, 40), +1)]

speed, paused = 1, False
dragging = False

running = True
while running:
    dt = clock.tick(60) / 1000

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                running = False
            elif event.key == pygame.K_RIGHT:
                replay.forward()
            elif event.key == pygame.K_LEFT:
                replay.back()
            elif event.key == pygame.K_SPACE:
                replay.auto = not replay.auto
            elif event.key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_EQUALS):
                speed = min(speed * 2, 16)
            elif event.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                speed = max(speed // 2, 1)
            elif event.key == pygame.K_l:
                log.visible = not log.visible
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and any(b.hit(event.pos) for b in buttons):
            replay.step(next(b.direction for b in buttons if b.hit(event.pos)))   # clic sur une flèche
        elif event.type == pygame.MOUSEWHEEL:
            camera.zoom_at(pygame.mouse.get_pos(), 1.15 ** event.y)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2):
            dragging = True
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2):
            dragging = False
        elif event.type == pygame.MOUSEMOTION and dragging:
            camera.pan(-event.rel[0], -event.rel[1])

    sdt = dt * speed
    for char in characters:
        char.update(sdt)
    replay.update(sdt)

    screen.fill((0, 0, 0))
    camera.draw(screen, map_surface)
    for char in characters:
        char.draw(screen, camera)
    for char in characters:
        char.draw_status(screen, camera)      # nouveau : 1re passe
    for char in characters:
        char.draw_speech(screen, camera)      # 2e passe, par-dessus les statuts
    replay.draw_filter(screen)
    replay.draw_hud(screen, speed)
    log.draw(screen)
    for b in buttons:
        b.draw(screen)
    pygame.display.flip()

pygame.quit()

