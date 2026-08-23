# A Tamagotchi for the AULA F75

A virtual pet that lives on the little screen in the top-right of the keyboard.
It gets hungry, bored, tired and grubby in real time, grows through five life
stages, gets sick if you neglect it, and dies if you ignore it for about a day.

```
$ python -m aula_pet status
PIXEL  (ADULT, 2D old)
  food  #########.  95.0
  fun   ########## 100.0
  rest  ########..  82.0
  wash  #########.  92.0
  hp    ########## 100.0
  weight 10g   mess 0   care slips 0
```

On the screen itself it's pixel art: the pet in the middle with a speech
bubble, its name and age along the top, hearts for health, and four stat bars
across the bottom.

## Getting it running

```bash
pip install Pillow          # the only hard dependency
python -m aula_pet hatch --name PIXEL
python -m aula_pet run --backend terminal
```

`run` draws the pet continuously and takes single keypresses:

| key | |
| --- | --- |
| `f` | feed a meal |
| `s` | feed a snack |
| `p` | play |
| `c` | clean up the mess |
| `m` | give medicine |
| `z` | sleep / wake |
| `h` | give it a pat |
| `q` | quit |

The same actions work as one-off commands from any terminal — handy for a
keyboard macro or a shell alias — and a running `run` picks the change up
straight away:

```bash
python -m aula_pet feed
python -m aula_pet play
python -m aula_pet status
```

## Getting it onto the keyboard

The F75's screen protocol isn't published, so there are two routes. Read
[`docs/protocol.md`](../docs/protocol.md) for the full picture.

**Route 1 — works today, no reverse engineering.** Render the pet at the
panel's size and upload it with AULA's own software (wired USB mode).

AULA's importer takes **pictures, not GIFs** — its file dialog filters to
`*.jpg;*.png` and you build the animation frame by frame in its editor. So
write the loop as numbered stills:

```bash
python -m aula_pet frames -o frames
```

Then in the software: **New**, **Import**, select every `pet_*.png` (click the
first, shift-click the last), **Upload to keyboard**.

For a single still image, or for any tool that does accept GIFs:

```bash
python -m aula_pet frame -o pet.png
python -m aula_pet gif -o pet.gif --seconds 4
```

Re-run whenever you want the screen to catch up with how the pet is doing.

**Route 2 — live frames over USB.** Find your keyboard, fill in the framing,
then turn writes on:

```bash
python -m aula_pet probe
python -m aula_pet config --set interface=1 --set usage_page=0xff00
python -m aula_pet config --set backend=hid --set confirmed=true
python -m aula_pet run
```

`confirmed` defaults to false and the `hid`/`serial` backends refuse to send
anything until you set it, because pushing unverified reports at keyboard
firmware is a bad way to spend an evening. Optional extras for this route:
`pip install hidapi` (USB HID) or `pip install pyserial` (serial screens).

## Backends

| `--backend` | what it does |
| --- | --- |
| `preview` | writes each frame to `pet.png` (default) |
| `window` | a live tkinter window |
| `terminal` | draws in the terminal with half-block characters |
| `hid` | sends frames to the keyboard over USB HID |
| `serial` | sends frames to a screen exposed as a serial port |
| `none` | renders and discards, for testing |

## Screen size

`240x135` is a guess at the F75's ~1.3" panel, not a verified number. Nothing in
the drawing code depends on it — the art is scaled from the target size — so
correcting it is one command:

```bash
python -m aula_pet config --set width=<real> --set height=<real>
```

## How the pet works

- **Time is real.** Stats carry a timestamp and catch up when the program
  starts, so closing it doesn't pause the pet.
- **Decay.** Food empties in ~2h45m, fun in ~4h, energy in ~4h45m, hygiene in
  ~8h (faster with mess on the floor).
- **Illness** is a per-minute roll that gets much likelier when the pet is
  starving, filthy, or standing next to two piles of poop.
- **Death** needs sustained neglect — around 20 hours of nothing at all. A
  night's sleep won't kill it; a weekend away will.
- **Growing up** runs EGG → BABY (3m) → CHILD (2h) → TEEN (12h) → ADULT (48h),
  and each stage has its own colour and silhouette.

Files: `~/.aula_pet/pet.json` (the pet) and `~/.aula_pet/device.json` (the
screen settings). Set `AULA_PET_HOME` to move both.

## Tests

```bash
python -m pytest tests/test_pet.py tests/test_render.py tests/test_protocol.py \
                 tests/test_config.py tests/test_display.py tests/test_cli.py -v
```

The HID transport is tested against a fake hidapi device, so the packet framing
is covered without needing the keyboard plugged in.
