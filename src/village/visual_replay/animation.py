import pygame
import math

FRAME = 48          # taille d'une case dans la feuille (le perso fait ~16 px à l'intérieur)
N_FRAMES = 4        # frames par animation
# ligne dans la feuille : 0 bas, 1 bas-droite, 2 droite, 3 haut-droite, 4 haut


def load_sheet(path):
    """Retourne {(ligne, miroir): [frames]} ; les versions miroir servent pour la gauche."""
    sheet = pygame.image.load(path).convert_alpha()
    anims = {}
    for row in range(5):
        frames = [sheet.subsurface((i * FRAME, row * FRAME, FRAME, FRAME)).copy()
                  for i in range(N_FRAMES)]
        anims[(row, False)] = frames
        anims[(row, True)] = [pygame.transform.flip(f, True, False) for f in frames]
    return anims


def direction_to_row(d):
    """Convertit un vecteur de déplacement en (ligne, miroir)."""
    # angle vertical par rapport à l'axe horizontal : +90° = plein bas, -90° = plein haut
    angle = math.degrees(math.atan2(d.y, abs(d.x)))
    if angle > 67.5:
        return 0, False                  # bas (symétrique, pas de miroir)
    if angle < -67.5:
        return 4, False                  # haut (symétrique, pas de miroir)
    row = 1 if angle > 22.5 else 3 if angle < -22.5 else 2
    return row, d.x < 0                  # miroir si on va vers la gauche