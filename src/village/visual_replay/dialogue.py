from collections import deque
import pygame
from speech import STYLES, get_font, wrap_text


class Note:
    """Auteur fictif des lignes du journal qui ne sont pas des paroles (faits, examens...)."""
    name = "Narrateur"
    color = (225, 205, 120)


class MessageLog:
    def __init__(self, maxlen=3, width=1000):
        self.maxlen = maxlen
        self.entries = deque(maxlen=maxlen)
        self.width = width
        self.visible = True

    def set_entries(self, entries):
        """entries : liste de (auteur, type, destinataire, texte), du plus ancien au plus récent."""
        self.entries = deque(entries[-self.maxlen:], maxlen=self.maxlen)

    def draw(self, screen):
        if not self.visible:
            return
        y = screen.get_height() - 10
        for speaker, kind, target, text in reversed(self.entries):
            if kind == "note":
                title = speaker.name
            else:
                title = f"{speaker.name} : {speaker.role} > {target.name if target else 'all'} : {target.role if target else "crowd"} ({kind})"
            font = get_font(20, italic=STYLES.get(kind, {}).get("italic", kind == "note"))
            head = get_font(22, bold=True).render(title, True, speaker.color)
            lines = [font.render(l, True, (235, 235, 235)) for l in wrap_text(text, font, self.width - 20)]
            h = head.get_height() + sum(l.get_height() for l in lines) + 12
            box = pygame.Surface((self.width, h), pygame.SRCALPHA)
            box.fill((20, 20, 30, 190))
            box.blit(head, (10, 6))
            ly = 6 + head.get_height()
            for l in lines:
                box.blit(l, (10, ly))
                ly += l.get_height()
            y -= h
            screen.blit(box, (10, y))
            y -= 4