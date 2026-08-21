"""Composes one frame of the pet for the keyboard screen.

Everything is laid out from the target width and height, so the same code
fills a 240x135 keyboard panel, a 128x128 one, or a big preview window. Sizes
are derived, never hardcoded -- the exact panel resolution of the F75 is a
config value (see `config.py`), not an assumption baked into the art.
"""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from . import sprites
from .pet import MAX_STAT, Pet

# Background gradients: (top, bottom)
SKY_DAY = ((120, 196, 236), (206, 238, 246))
SKY_NIGHT = ((22, 26, 58), (58, 54, 104))
SKY_SICK = ((150, 154, 120), (198, 200, 168))
SKY_DEAD = ((60, 60, 72), (110, 110, 124))

GROUND_DAY = (128, 200, 132)
GROUND_NIGHT = (44, 58, 72)
GROUND_DEAD = (86, 86, 96)

INK = (28, 26, 44)
INK_NIGHT = (222, 226, 245)

BARS = (
    # attribute, label, colour when healthy
    ("fullness", "FOOD", (246, 166, 72)),
    ("happiness", "FUN", (242, 132, 178)),
    ("energy", "REST", (110, 176, 246)),
    ("hygiene", "WASH", (104, 214, 208)),
)

LOW = (226, 78, 78)

#: Frames in one full animation cycle. Exported so `gif` can write whole
#: loops -- a GIF cut mid-cycle can come out as a single still frame.
ANIM_PERIOD = 16


def _gradient(size: tuple[int, int], top: tuple, bottom: tuple) -> Image.Image:
    width, height = size
    img = Image.new("RGB", (1, height))
    pixels = img.load()
    for y in range(height):
        t = y / max(1, height - 1)
        pixels[0, y] = tuple(int(a + (b - a) * t) for a, b in zip(top, bottom))
    return img.resize((width, height), Image.BILINEAR)


def _face_for(pet: Pet, frame: int) -> str:
    mood = pet.mood
    if mood in ("DEAD", "SLEEP", "SICK", "SAD"):
        return {"DEAD": "DEAD", "SLEEP": "SLEEP", "SICK": "SICK", "SAD": "SAD"}[mood]
    # A blink every cycle keeps a still pet from looking frozen.
    if frame % ANIM_PERIOD in (0, 1):
        return "SLEEP"
    return "HAPPY" if mood == "HAPPY" else "OK"


def _bar(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, height: int,
         value: float, color: tuple, night: bool) -> None:
    frame_color = INK_NIGHT if night else INK
    back = (40, 44, 70) if night else (250, 250, 252)
    draw.rectangle([x, y, x + width - 1, y + height - 1], fill=back, outline=frame_color)
    fill_width = int((width - 2) * max(0.0, min(1.0, value / MAX_STAT)))
    if fill_width:
        shade = LOW if value <= 25 else color
        draw.rectangle([x + 1, y + 1, x + fill_width, y + height - 2], fill=shade)


def render(pet: Pet, size: tuple[int, int], frame: int = 0,
           now: float | None = None) -> Image.Image:
    """Draw the pet and its status onto an RGB image of `size`."""
    now = pet.last_tick if now is None else now
    width, height = size
    night = pet.asleep or not pet.alive

    if not pet.alive:
        sky, ground = SKY_DEAD, GROUND_DEAD
    elif pet.asleep:
        sky, ground = SKY_NIGHT, GROUND_NIGHT
    elif pet.sick:
        sky, ground = SKY_SICK, GROUND_DAY
    else:
        sky, ground = SKY_DAY, GROUND_DAY

    img = _gradient(size, *sky)
    draw = ImageDraw.Draw(img)
    ink = INK_NIGHT if night else INK

    pad = max(2, width // 60)
    font_scale = max(1, min(height // 45, width // 80))
    line = sprites.GLYPH_H * font_scale

    # --- header: name, hearts, age -----------------------------------------
    sprites.draw_text(img, pet.name, pad, pad, ink, font_scale)
    age_text = f"{pet.age_text(now)} {pet.stage}"
    sprites.draw_text(img, age_text, width - pad, pad, ink, font_scale, align="right")

    heart_scale = max(1, font_scale - 1)
    hearts = int(math.ceil(pet.health / 20.0)) if pet.alive else 0
    heart_w, heart_h = len(sprites.HEART[0]), len(sprites.HEART)
    heart_y = pad + line + max(1, pad // 2)
    for i in range(hearts):
        sprites.blit(img, sprites.HEART, pad + i * (heart_w + 1) * heart_scale,
                     heart_y, heart_scale)
    header_bottom = heart_y + heart_h * heart_scale

    # --- stat bars along the bottom ----------------------------------------
    bar_h = max(4, height // 20)
    label_h = sprites.GLYPH_H
    block_h = label_h + 1 + bar_h
    block_y = height - pad - block_h
    cell_w = (width - pad * 2) // len(BARS)
    for index, (attr, label, color) in enumerate(BARS):
        x = pad + index * cell_w
        sprites.draw_text(img, label, x, block_y, ink, 1)
        _bar(draw, x, block_y + label_h + 1, cell_w - pad, bar_h,
             getattr(pet, attr), color, night)

    # --- the floor the pet stands on ---------------------------------------
    floor_y = block_y - max(2, pad)
    draw.rectangle([0, floor_y, width, floor_y + max(1, height // 60)], fill=ground)

    # --- what the pet has to say -------------------------------------------
    message = pet.note if (pet.note and now < pet.note_until) else ""
    if not message and pet.alive and pet.needs:
        message = f"WANTS {pet.needs[0]}"
    if not pet.alive:
        message = f"RIP - {pet.death_cause}"

    bubble_text = None
    band_bottom = header_bottom
    if message:
        # Shrink (then clip) so a long message can never run off the panel.
        room = width - pad * 4
        text_scale = font_scale
        while text_scale > 1 and sprites.text_size(message, text_scale)[0] > room:
            text_scale -= 1
        while len(message) > 4 and sprites.text_size(message, text_scale)[0] > room:
            message = message[:-1]
        bubble_text = sprites.text_image(message, ink, text_scale)
        band_bottom = header_bottom + bubble_text.height + pad * 2

    # --- the pet -----------------------------------------------------------
    stage = pet.stage if pet.alive else "GHOST"
    body, anchor = sprites.BODIES[stage]
    stage_palette = sprites.STAGE_COLORS.get(stage, {})

    head_room = max(len(body), floor_y - band_bottom)
    scale = max(1, min(head_room // len(body), (width // 2) // len(body[0])))
    pet_w, pet_h = len(body[0]) * scale, len(body) * scale

    bob = 0
    if pet.alive and not pet.asleep:
        bob = -scale if frame % 8 < 4 else 0
    elif not pet.alive:
        bob = -scale if frame % 16 < 8 else 0

    pet_x = (width - pet_w) // 2
    pet_y = floor_y - pet_h + bob

    if pet.alive:
        shadow = Image.new("RGBA", (pet_w * 3 // 5, max(1, scale // 2)), (0, 0, 0, 45))
        img.paste(shadow, (pet_x + (pet_w - shadow.width) // 2,
                           floor_y - shadow.height), shadow)

    sprites.blit(img, body, pet_x, pet_y, scale, stage_palette)
    if anchor:
        face = sprites.FACES[_face_for(pet, frame)]
        sprites.blit(img, face, pet_x + anchor[0] * scale, pet_y + anchor[1] * scale, scale)

    # --- mess on the floor -------------------------------------------------
    poop_scale = max(1, scale // 2)
    poop_w = len(sprites.POOP[0]) * poop_scale
    for i in range(pet.poops):
        x = width - pad - (i + 1) * (poop_w + poop_scale)
        sprites.blit(img, sprites.POOP, x,
                     floor_y - len(sprites.POOP) * poop_scale, poop_scale)

    # --- floating Zs while asleep ------------------------------------------
    if pet.asleep and pet.alive:
        for i in range(3):
            phase = (frame // 2 + i) % 4
            z_scale = max(1, font_scale - 1) + (i == 2)
            sprites.draw_text(img, "Z", pet_x + pet_w - scale + i * z_scale * 4,
                              pet_y - phase * z_scale * 2, INK_NIGHT, z_scale)

    # --- speech bubble -----------------------------------------------------
    if bubble_text is not None:
        box_x = (width - bubble_text.width) // 2
        box_y = header_bottom + pad
        draw.rectangle([box_x - pad, box_y - pad // 2,
                        box_x + bubble_text.width + pad, box_y + bubble_text.height + pad // 2],
                       fill=(40, 44, 70) if night else (255, 255, 255), outline=ink)
        img.paste(bubble_text, (box_x, box_y), bubble_text)

    return img


def render_frames(pet: Pet, size: tuple[int, int], count: int,
                  start: int = 0) -> list[Image.Image]:
    """A short animation loop of the pet in its current state."""
    return [render(pet, size, frame=start + i) for i in range(count)]
