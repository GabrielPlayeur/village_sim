import pygame
import math

class Camera:
    def __init__(self, view_size, world_size, max_zoom=6.0):
        self.vw, self.vh = view_size      # taille de la fenêtre
        self.ww, self.wh = world_size     # taille de la carte en pixels
        # zoom minimum : la carte remplit au moins la fenêtre (pas de bords noirs)
        self.min_zoom = max(self.vw / self.ww, self.vh / self.wh)
        self.max_zoom = max_zoom
        self.zoom = max(self.min_zoom, 1.0)
        self.x = 0.0   # coin haut-gauche de la vue, en coordonnées monde
        self.y = 0.0

    def clamp(self):
        view_w, view_h = self.vw / self.zoom, self.vh / self.zoom
        self.x = max(0, min(self.x, self.ww - view_w))
        self.y = max(0, min(self.y, self.wh - view_h))

    def pan(self, dx_screen, dy_screen):
        """Déplace la caméra de dx/dy pixels *écran* (vitesse constante quel que soit le zoom)."""
        self.x += dx_screen / self.zoom
        self.y += dy_screen / self.zoom
        self.clamp()

    def zoom_at(self, screen_pos, factor):
        """Zoom centré sur un point de l'écran (la position de la souris)."""
        wx, wy = self.screen_to_world(screen_pos)
        self.zoom = max(self.min_zoom, min(self.zoom * factor, self.max_zoom))
        # on recale pour que le point sous la souris reste au même endroit
        self.x = wx - screen_pos[0] / self.zoom
        self.y = wy - screen_pos[1] / self.zoom
        self.clamp()

    def screen_to_world(self, pos):
        return self.x + pos[0] / self.zoom, self.y + pos[1] / self.zoom

    def world_to_screen(self, pos):
        return (pos[0] - self.x) * self.zoom, (pos[1] - self.y) * self.zoom

    def draw(self, screen, world_surface):
        rect = pygame.Rect(
            int(self.x), int(self.y),
            math.ceil(self.vw / self.zoom), math.ceil(self.vh / self.zoom),
        ).clip(world_surface.get_rect())
        part = world_surface.subsurface(rect)
        size = (round(rect.w * self.zoom), round(rect.h * self.zoom))
        screen.blit(pygame.transform.scale(part, size), (0, 0))  # scale = pixel art net