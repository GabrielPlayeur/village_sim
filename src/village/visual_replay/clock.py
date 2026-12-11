"""The clock in the top-left corner: a window on the sky above the hour and the day.

A disc turns once a day behind the window, the sun on one side and the moon on the other,
so the sun stands on top at noon and the moon at midnight.
"""

import math

import pygame
import ui
from speech import get_font

WIDTH = 124
DIAL = 46  # radius of the sky window
SUN = (255, 214, 90)
MOON = (230, 232, 245)
GROUND = (70, 112, 62)

# hour -> sky colour, the colours in between are blended
SKY = [
    (0.0, (16, 20, 52)),
    (5.0, (22, 26, 64)),
    (6.5, (238, 150, 112)),
    (8.0, (112, 172, 232)),
    (17.0, (112, 172, 232)),
    (18.5, (228, 118, 88)),
    (20.0, (28, 30, 70)),
    (24.0, (16, 20, 52)),
]


def day_hour(tick: int, ticks_per_day: int) -> float:
    """Hour of the day, with its fraction; tick 0 is 06:00."""
    return (6 + (tick % ticks_per_day) * 24 / ticks_per_day) % 24


def sky_angle(tick: int, ticks_per_day: int) -> float:
    """Angle of the sun on the disc, in degrees: 0 at noon (top), 180 at midnight."""
    return ((day_hour(tick, ticks_per_day) - 12) * 15) % 360


def sky_colour(hour: float) -> tuple[int, int, int]:
    for (h0, c0), (h1, c1) in zip(SKY, SKY[1:]):
        if h0 <= hour <= h1:
            k = (hour - h0) / (h1 - h0) if h1 > h0 else 0
            return tuple(round(a + (b - a) * k) for a, b in zip(c0, c1))
    return SKY[0][1]


def _sky(tick, ticks_per_day):
    """The half disc of sky, with the sun, the moon and, at night, a few stars."""
    size = (2 * DIAL, DIAL)
    sky = pygame.Surface(size, pygame.SRCALPHA)
    hour = day_hour(tick, ticks_per_day)
    colour = sky_colour(hour)
    sky.fill(colour)
    if sum(colour) < 200:
        for sx, sy in ((14, 30), (28, 12), (52, 8), (70, 22), (80, 36), (40, 26), (60, 38)):
            sky.set_at((sx, sy), (235, 235, 255))
    centre = pygame.Vector2(DIAL, DIAL)
    angle = math.radians(sky_angle(tick, ticks_per_day))
    radius = DIAL - 14
    sun = centre + radius * pygame.Vector2(math.sin(angle), -math.cos(angle))
    moon = centre - (sun - centre)
    for i in range(8):
        ray = math.radians(i * 45)
        start = sun + 10 * pygame.Vector2(math.cos(ray), math.sin(ray))
        end = sun + 13 * pygame.Vector2(math.cos(ray), math.sin(ray))
        pygame.draw.line(sky, SUN, start, end, 2)
    pygame.draw.circle(sky, SUN, sun, 8)
    pygame.draw.circle(sky, MOON, moon, 7)
    pygame.draw.circle(sky, colour, moon + (4, -2), 6)  # the crescent
    # hills on the horizon
    pygame.draw.ellipse(sky, GROUND, (-10, DIAL - 10, 60, 24))
    pygame.draw.ellipse(sky, GROUND, (36, DIAL - 8, 70, 24))
    # keep only the half disc
    mask = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), centre, DIAL)
    sky.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return sky


def _play_sign(screen, pos, auto):
    x, y = pos
    if auto:
        pygame.draw.polygon(screen, ui.TEXT, [(x, y), (x, y + 14), (x + 12, y + 7)])
    else:
        pygame.draw.rect(screen, ui.TEXT, (x, y, 4, 14))
        pygame.draw.rect(screen, ui.TEXT, (x + 7, y, 4, 14))


def draw_clock(screen, topleft, tick, ticks_per_day, day, auto, speed) -> pygame.Rect:
    """Draw the clock; returns the rectangle it covers."""
    x, y = topleft
    rect = pygame.Rect(x, y, WIDTH, 150)
    ui.panel(screen, rect)
    window = pygame.Rect(0, 0, 2 * DIAL, DIAL)
    window.midtop = (rect.centerx, y + 10)
    screen.blit(_sky(tick, ticks_per_day), window)
    centre = (window.centerx, window.bottom)
    pygame.draw.arc(
        screen, ui.BORDER, (centre[0] - DIAL, centre[1] - DIAL, 2 * DIAL, 2 * DIAL),
        0, math.pi, 2,
    )
    pygame.draw.line(screen, ui.BORDER, (window.left, window.bottom), (window.right, window.bottom), 2)

    minutes = round(day_hour(tick, ticks_per_day) * 60)
    hour_text = f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"
    label = get_font(34, bold=True).render(hour_text, True, ui.TEXT)
    screen.blit(label, label.get_rect(midtop=(rect.centerx, window.bottom + 6)))
    day_label = get_font(22).render(f"Day {day}", True, ui.ACCENT)
    top = window.bottom + 6 + label.get_height() + 2
    screen.blit(day_label, day_label.get_rect(midtop=(rect.centerx, top)))
    speed_label = get_font(20).render(f"×{speed}", True, ui.MUTED)
    row = top + day_label.get_height() + 4
    left = rect.centerx - (16 + speed_label.get_width()) // 2
    _play_sign(screen, (left, row), auto)
    screen.blit(speed_label, (left + 18, row))
    return rect
