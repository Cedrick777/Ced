"""Sprites and frame composition."""

import pytest
from PIL import Image

from aula_pet import sprites
from aula_pet.pet import Pet
from aula_pet.render import render, render_frames

SIZES = [(240, 135), (128, 128), (160, 80), (80, 160), (320, 240), (64, 64)]


def test_every_sprite_is_a_rectangle():
    grids = [body for body, _ in sprites.BODIES.values()]
    grids += list(sprites.FACES.values()) + [sprites.POOP, sprites.HEART]
    for grid in grids:
        assert len({len(row) for row in grid}) == 1


def test_sprites_only_use_known_palette_characters():
    grids = [body for body, _ in sprites.BODIES.values()]
    grids += list(sprites.FACES.values()) + [sprites.POOP, sprites.HEART]
    used = {char for grid in grids for row in grid for char in row}
    assert used <= set(sprites.PALETTE)


def test_faces_fit_inside_their_bodies():
    face_w, face_h = len(sprites.FACES["OK"][0]), len(sprites.FACES["OK"])
    for stage, (body, anchor) in sprites.BODIES.items():
        if anchor is None:
            continue
        x, y = anchor
        assert x + face_w <= len(body[0]), f"{stage} face overflows sideways"
        assert y + face_h <= len(body), f"{stage} face overflows downwards"


def test_every_stage_has_art():
    pet = Pet.hatch(now=0)
    for stage, _ in [(s, 0) for s, _ in sprites.BODIES.items()]:
        assert stage in sprites.BODIES
    from aula_pet.pet import STAGES
    for name, _ in STAGES:
        assert name in sprites.BODIES


def test_font_glyphs_are_all_3x5():
    for char, glyph in sprites.FONT.items():
        assert len(glyph) == sprites.GLYPH_H, char
        assert all(len(row) == sprites.GLYPH_W for row in glyph), char


def test_text_image_measures_what_it_draws():
    for scale in (1, 2, 3):
        img = sprites.text_image("HELLO 42", (0, 0, 0), scale)
        assert img.size == sprites.text_size("HELLO 42", scale)


def test_unknown_characters_do_not_crash():
    assert sprites.text_image("héllo~", (0, 0, 0)).width > 0


def test_blit_respects_transparency():
    canvas = Image.new("RGB", (16, 16), (255, 0, 0))
    sprites.blit(canvas, ["..", ".o"], 0, 0, scale=1)
    assert canvas.getpixel((0, 0)) == (255, 0, 0)      # transparent cell
    assert canvas.getpixel((1, 1)) == sprites.PALETTE["o"]


@pytest.mark.parametrize("size", SIZES)
def test_renders_at_any_size(size):
    pet = Pet.hatch("CED", now=0)
    pet.tick(now=3600)
    img = render(pet, size, frame=2)
    assert img.size == size
    assert img.mode == "RGB"


@pytest.mark.parametrize("state", ["fine", "hungry", "asleep", "sick", "dead", "messy"])
def test_renders_every_state(state):
    pet = Pet.hatch("CED", now=0)
    pet.last_tick = 3600 * 5
    if state == "hungry":
        pet.fullness = 0
    elif state == "asleep":
        pet.asleep = True
    elif state == "sick":
        pet.sick = True
    elif state == "dead":
        pet.alive, pet.death_cause = False, "UNTREATED ILLNESS"
    elif state == "messy":
        pet.poops = 4
    assert render(pet, (240, 135), frame=1).size == (240, 135)


def test_long_messages_stay_inside_the_frame():
    pet = Pet.hatch("CED", now=0)
    pet.last_tick = 60
    pet.note = "A VERY LONG MESSAGE THAT WOULD NEVER FIT ON A TINY SCREEN"
    pet.note_until = 1e12
    img = render(pet, (128, 64), frame=0, now=60)
    assert img.size == (128, 64)


def test_animation_frames_actually_differ():
    pet = Pet.hatch("CED", now=0)
    pet.last_tick = 3600
    frames = render_frames(pet, (240, 135), 8)
    assert len(frames) == 8
    assert len({f.tobytes() for f in frames}) > 1


def test_stage_colours_change_the_picture():
    baby = Pet.hatch("CED", now=0)
    baby.last_tick = 60 * 10
    adult = Pet.hatch("CED", now=0)
    adult.last_tick = 3600 * 60
    assert baby.stage != adult.stage
    assert render(baby, (240, 135), 0).tobytes() != render(adult, (240, 135), 0).tobytes()
