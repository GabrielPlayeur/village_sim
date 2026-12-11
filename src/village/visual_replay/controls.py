import pygame


class ArrowButton:
    """Bouton flèche : direction = -1 (reculer) ou +1 (avancer)."""
    def __init__(self, center, direction, size=46):
        self.rect = pygame.Rect(0, 0, size, size)
        self.rect.center = center
        self.direction = direction

    def hit(self, pos):
        return self.rect.collidepoint(pos)

    def draw(self, screen):
        hover = self.rect.collidepoint(pygame.mouse.get_pos())
        w, h = self.rect.size
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(surf, (75, 75, 100, 235) if hover else (30, 30, 45, 210), surf.get_rect(), border_radius=10)
        pygame.draw.rect(surf, (230, 230, 230), surf.get_rect(), 2, border_radius=10)
        d = self.direction
        pygame.draw.polygon(surf, (240, 240, 240),
                            [(w / 2 + d * 8, h / 2), (w / 2 - d * 8, h / 2 - 12), (w / 2 - d * 8, h / 2 + 12)])
        screen.blit(surf, self.rect)