import pygame
import math

class Camera:
    def __init__(self, view_size, world_size, max_zoom=6.0):
        self.vw, self.vh = view_size      # window size
        self.ww, self.wh = world_size     # map size in pixels
        # smallest zoom: the map fills the window (no black edges)
        self.min_zoom = max(self.vw / self.ww, self.vh / self.wh)
        self.max_zoom = max_zoom
        self.zoom = max(self.min_zoom, 1.0)
        self.x = 0.0   # top-left corner of the view, in world coordinates
        self.y = 0.0

    def clamp(self):
        view_w, view_h = self.vw / self.zoom, self.vh / self.zoom
        self.x = max(0, min(self.x, self.ww - view_w))
        self.y = max(0, min(self.y, self.wh - view_h))

    def pan(self, dx_screen, dy_screen):
        """Move by dx/dy *screen* pixels (same speed at any zoom)."""
        self.x += dx_screen / self.zoom
        self.y += dy_screen / self.zoom
        self.clamp()

    def pan_to(self, world_point, dt, speed=900):
        """Move the view centre towards a world point at `speed` screen pixels a second.
        Returns True once there (or as close as the map edges allow)."""
        cx, cy = self.x + self.vw / self.zoom / 2, self.y + self.vh / self.zoom / 2
        dx, dy = world_point[0] - cx, world_point[1] - cy
        distance = (dx * dx + dy * dy) ** 0.5
        reach = speed * dt / self.zoom
        before = (self.x, self.y)
        if distance <= reach:
            self.x += dx
            self.y += dy
        else:
            self.x += dx / distance * reach
            self.y += dy / distance * reach
        self.clamp()
        return distance <= reach or (self.x, self.y) == before

    def zoom_at(self, screen_pos, factor):
        """Zoom around a point of the screen (the mouse)."""
        wx, wy = self.screen_to_world(screen_pos)
        self.zoom = max(self.min_zoom, min(self.zoom * factor, self.max_zoom))
        # keep the point under the mouse where it was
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