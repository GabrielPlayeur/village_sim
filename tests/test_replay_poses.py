"""The villagers' poses, idle breathing and markers, drawn in code."""

from pathlib import Path

import pytest

pygame = pytest.importorskip("pygame")
pytest.importorskip("pytmx")

VIEWER = Path(__file__).parent.parent / "src" / "village" / "visual_replay"


@pytest.fixture(autouse=True)
def window(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.syspath_prepend(str(VIEWER))
    pygame.init()
    return pygame.display.set_mode((1200, 900))


def pixels(surface):
    return pygame.image.tobytes(surface, "RGBA")


def villager(role="baker"):
    from animation import load_sheet
    from Character import Character
    from loop import IDLE_SHEET, WALK_SHEET

    character = Character(
        "Berenice", role, load_sheet(WALK_SHEET), (0, 0), idle_animations=load_sheet(IDLE_SHEET)
    )
    character.teleport("bakery")
    return character


def test_every_pose_has_four_frames_of_the_sheet_size():
    import poses

    for name in poses.POSES:
        frames = poses.frames(name, (130, 150, 205))
        assert len(frames) == 4 and all(f.get_size() == (48, 48) for f in frames)


def test_a_pose_keeps_the_feet_where_the_sprite_has_them():
    import poses

    standing = poses.frames("think", (255, 255, 255))[0].get_bounding_rect()
    assert standing.bottom == 48


def test_the_tint_colours_the_body_not_the_props():
    import poses

    blue = poses.frames("work", (130, 150, 205))[0]
    gold = poses.frames("work", (225, 185, 110))[0]
    assert blue.get_at((30, 43)) == gold.get_at((30, 43))  # anvil top (draft x 19, y 21)
    assert blue.get_at((22, 35)) != gold.get_at((22, 35))  # head (draft x 11, y 13)


def test_a_standing_villager_breathes():
    character = villager()
    seen = set()
    for _ in range(20):
        seen.add(pixels(character.image))
        character.update(0.05)
    assert len(seen) > 1


def test_a_villager_with_a_pose_shows_it():
    import poses
    from Character import ROLE_TINTS

    character = villager()
    character.pose = "sleep"
    frames = {pixels(f) for f in poses.frames("sleep", ROLE_TINTS["baker"])}
    for _ in range(10):
        assert pixels(character.image) in frames
        character.update(0.1)


def test_every_marker_has_an_icon():
    import icons

    for name in icons.MARKERS:
        assert icons.icon(name).get_size() == (32, 32)


def test_icons_are_not_blank():
    import icons

    for name in icons.MARKERS:
        box = icons.icon(name).get_bounding_rect()
        assert box.width * box.height >= 100, name


def test_the_marker_sits_above_the_head():
    from Camera import Camera

    camera = Camera((1200, 900), (2000, 2000))
    character = villager()
    assert character.marker_rect(camera) is None
    character.marker = "work"
    rect = character.marker_rect(camera)
    assert rect.bottom <= character.hitbox(camera).top + 4
    assert abs(rect.centerx - character.hitbox(camera).centerx) <= 2


def test_a_strolling_villager_stays_in_their_building():
    from Character import CHARACTER_HOUSE_POSITIONS

    character = villager()
    spots = [pygame.Vector2(p["bakery"]) for p in CHARACTER_HOUSE_POSITIONS.values()]

    def near_a_path(pos):
        for a in spots:
            for b in spots:
                ab = b - a
                k = 0 if ab.length_squared() == 0 else max(0, min(1, (pos - a).dot(ab) / ab.length_squared()))
                if (a + ab * k - pos).length() < 2:
                    return True
        return False

    character.stroll = True
    moved = False
    for _ in range(1200):
        character.update(0.05)
        assert character.in_house == (True, "bakery")
        assert near_a_path(character.pos)
        moved = moved or character.pos != pygame.Vector2(CHARACTER_HOUSE_POSITIONS["baker"]["bakery"])
    assert moved


def test_stopping_a_stroll_puts_the_villager_back_on_their_spot():
    from Character import CHARACTER_HOUSE_POSITIONS

    character = villager()
    character.stroll = True
    for _ in range(400):
        character.update(0.05)
    character.stop_stroll()
    assert character.pos == pygame.Vector2(CHARACTER_HOUSE_POSITIONS["baker"]["bakery"])
    assert not character.wandering


def test_a_villager_faces_another():
    character, other = villager(), villager("guard")
    other.pos = character.pos + pygame.Vector2(-50, 0)
    character.face(other)
    assert character.facing == (2, True)
