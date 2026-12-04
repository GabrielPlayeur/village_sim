import pygame
import pytmx
from pathlib import Path

from Camera import Camera
from Character import Character, ROLE_TINTS, CHARACTER_HOUSE_POSITIONS
from animation import load_sheet

# base_map.py est dans src/village/visual_replay/ → la racine du projet est 3 niveaux plus haut
ROOT = Path(__file__).resolve().parents[3]
MAP_PATH = ROOT / "assets" / "Map" / "map.tmx"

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


WALK_ANIMATIONS = load_sheet("assets/Character/walk/16x16 Walk-Sheet.png")
IDLE_ANIMATIONS = load_sheet("assets/Character/idle/16x16 Idle-Sheet.png")



gabriel = Character("Gabriel","guard",walk_animations=WALK_ANIMATIONS, pos=(400, 400))
tom = Character("Tom","tavern_keeper", walk_animations=WALK_ANIMATIONS, pos=(600, 400))
candis = Character("Candis","farmer", walk_animations=WALK_ANIMATIONS, pos=(400, 600))
esteban = Character("esteban","baker", walk_animations=WALK_ANIMATIONS, pos=(400, 400))
gosha = Character("gosha","apprentice", walk_animations=WALK_ANIMATIONS, pos=(600, 400))
enzo = Character("enzo","villager_1", walk_animations=WALK_ANIMATIONS, pos=(400, 600))
raph = Character("raph","villager_2", walk_animations=WALK_ANIMATIONS, pos=(400, 400))
zoe = Character("zoe","villager_3", walk_animations=WALK_ANIMATIONS, pos=(600, 400))
characters = [gabriel, tom, candis, esteban, gosha, enzo, raph, zoe]


KEY_DESTINATIONS = {
    pygame.K_0: "house_1",
    pygame.K_1: "house_2",
    pygame.K_2: "house_3",
    pygame.K_3: "bakery",
    pygame.K_4: "farm",
    pygame.K_5: "guard_post",
    pygame.K_6: "tavern",
}

running = True
while running:
    dt = clock.tick(60) / 1000

    for char in characters:
        char.update(dt)

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                running = False
            elif event.key == pygame.K_SPACE:
                for char in characters:
                    char.enter_house("house_1")
            elif event.key in KEY_DESTINATIONS:
                characters[0].move_to(KEY_DESTINATIONS[event.key])

        elif event.type == pygame.MOUSEWHEEL:
            camera.zoom_at(pygame.mouse.get_pos(), 1.15 ** event.y)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2):
            dragging = True
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2):
            dragging = False
        elif event.type == pygame.MOUSEMOTION and dragging:
            camera.pan(-event.rel[0], -event.rel[1])



    screen.fill((0, 0, 0))
    camera.draw(screen, map_surface)
    for char in characters:
        char.draw(screen, camera)
    pygame.display.flip()

pygame.quit()

