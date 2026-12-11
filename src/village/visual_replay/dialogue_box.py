"""The box at the bottom of the screen where the line being said is typed out."""

import pygame
import ui
from speech import EMOTION_BORDER, get_font, wrap_text

TYPING = 40  # characters a second
PAD = 18
PORTRAIT = 4  # scale of the speaker's sprite
TEXT_SIZE = 24


class DialogueBox:
    def __init__(self, size):
        self.size = size
        self.width = min(900, size[0] - 40)
        self.bottom = size[1] - 20
        self.visible = False
        self.summary = None
        self.text = ""
        self.head = ""
        self.overheard = ""
        self.counter = ""
        self.emotion = None
        self.portrait = None
        self.typed = 0.0
        self.rect = pygame.Rect(0, 0, self.width, 0)
        self.button = ui.Button((0, 0, 160, 34), "Skip >>")  # Continue >> after a Skip
        self.skip_button = self.button
        self._layout()

    # ------------------------------------------------------------ content

    def show(self, line, summary, turn, turns, speaker_role, names, portrait=None):
        """A line of a conversation (turn of turns), or its summary; None hides the box."""
        self.visible = line is not None
        self.summary = summary
        self.button.label = "Continue >>" if summary else "Skip >>"
        if line is None:
            return
        name = names.get(line.speaker) or line.speaker.capitalize()
        job = ui.job(speaker_role) if speaker_role else ""
        who = f"{name} · {job}" if job else name
        if line.target is None:
            self.head = f"{who} to everyone"
        else:
            other = names.get(line.target) or line.target.capitalize()
            self.head = f"{who} whispers to {other}" if line.kind == "whisper" else f"{who} to {other}"
        heard = [names.get(n) or n.capitalize() for n in line.overheard]
        self.overheard = f"Overheard by {', '.join(heard)}" if heard else ""
        self.counter = f"{turn} / {turns}"
        self.emotion = line.emotion
        self.portrait = portrait
        if summary:
            self.text = summary
            self.typed = len(summary)
        else:
            self.text = line.text
            self.typed = 0.0
        self._layout()

    @property
    def done(self):
        return self.typed >= len(self.text)

    def complete(self):
        self.typed = len(self.text)

    def update(self, dt):
        if not self.done:
            self.typed = min(len(self.text), self.typed + TYPING * dt)

    def set_bottom(self, bottom):
        if bottom != self.bottom:
            self.bottom = bottom
            self._layout()

    # ------------------------------------------------------------ drawing

    def _text_width(self):
        return self.width - 2 * PAD - (16 * PORTRAIT + PAD)

    def _layout(self):
        font = get_font(TEXT_SIZE)
        lines = wrap_text(self.text, font, self._text_width()) or [""]
        height = PAD + 30 + len(lines) * (font.get_linesize() + 2) + 8
        if self.overheard:
            height += 26
        height += 44  # counter and Skip
        height = max(height, 16 * PORTRAIT + 2 * PAD)
        self.rect = pygame.Rect(0, 0, self.width, height)
        self.rect.midbottom = (self.size[0] // 2, self.bottom)
        self.skip_button.rect.bottomright = (self.rect.right - PAD, self.rect.bottom - 12)

    def draw(self, screen):
        if not self.visible:
            return
        ui.panel(screen, self.rect)
        x, y = self.rect.x + PAD, self.rect.y + PAD
        if self.portrait is not None:
            sprite = self.portrait.subsurface(self.portrait.get_bounding_rect())
            big = pygame.transform.scale_by(sprite, PORTRAIT)
            screen.blit(big, big.get_rect(midtop=(x + 8 * PORTRAIT, y + 6)))
        x += 16 * PORTRAIT + PAD
        width = self._text_width()
        if self.summary:
            ui.text(screen, "Summary", (x, y), 26, ui.ACCENT, bold=True)
        else:
            label = get_font(26, bold=True).render(self.head, True, ui.ACCENT)
            screen.blit(label, (x, y))
            if self.emotion and self.emotion != "neutral":
                self._emotion_tag(screen, (x + label.get_width() + 12, y + 2))
        y += 32
        font = get_font(TEXT_SIZE)
        shown = self.text[: int(self.typed)]
        for row in wrap_text(self.text, font, width):
            part, shown = shown[: len(row)], shown[len(row):].lstrip()
            screen.blit(font.render(part, True, ui.TEXT), (x, y))
            y += font.get_linesize() + 2
        if self.overheard and not self.summary:
            y += 6
            heard = get_font(20, italic=True).render(self.overheard, True, ui.MUTED)
            screen.blit(heard, (x, y))
        counter = get_font(20).render(self.counter, True, ui.MUTED)
        button = self.skip_button.rect
        screen.blit(counter, counter.get_rect(midright=(button.left - 14, button.centery)))
        self.button.draw(screen)

    def _emotion_tag(self, screen, pos):
        colour = EMOTION_BORDER.get(self.emotion, ui.MUTED)
        label = get_font(18, bold=True).render(self.emotion, True, (255, 255, 255))
        rect = label.get_rect(topleft=(pos[0] + 8, pos[1] + 3)).inflate(16, 6)
        pygame.draw.rect(screen, colour, rect, border_radius=10)
        screen.blit(label, label.get_rect(center=rect.center))
