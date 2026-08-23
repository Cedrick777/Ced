"""Command line for the pet: one-shot actions, and the loop that draws it."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .config import DeviceConfig, default_config_path
from .display import DisplayError, open_display
from .pet import MAX_STAT, Pet, default_state_path
from .render import ANIM_PERIOD, render

KEY_HELP = [
    ("f", "feed a meal"),
    ("s", "feed a snack"),
    ("p", "play"),
    ("c", "clean up"),
    ("m", "give medicine"),
    ("z", "sleep / wake"),
    ("h", "give it a pat"),
    ("q", "quit"),
]


# --------------------------------------------------------------------- helpers

def _bar(value: float, width: int = 10) -> str:
    filled = int(round(width * max(0.0, min(1.0, value / MAX_STAT))))
    return "#" * filled + "." * (width - filled)


def status_text(pet: Pet) -> str:
    lines = [
        f"{pet.name}  ({pet.stage}, {pet.age_text()} old)",
        f"  food  {_bar(pet.fullness)} {pet.fullness:5.1f}",
        f"  fun   {_bar(pet.happiness)} {pet.happiness:5.1f}",
        f"  rest  {_bar(pet.energy)} {pet.energy:5.1f}",
        f"  wash  {_bar(pet.hygiene)} {pet.hygiene:5.1f}",
        f"  hp    {_bar(pet.health)} {pet.health:5.1f}",
        f"  weight {pet.weight:.0f}g   mess {pet.poops}   care slips {pet.care_mistakes}",
    ]
    if not pet.alive:
        lines.append(f"  ** {pet.name} is gone: {pet.death_cause.lower()} **")
        lines.append("  start again with: python -m aula_pet hatch --name NEWNAME --force")
    else:
        if pet.asleep:
            lines.append("  asleep")
        if pet.sick:
            lines.append("  sick - needs medicine")
        if pet.needs:
            lines.append(f"  wants: {', '.join(pet.needs).lower()}")
    return "\n".join(lines)


def load_pet(args) -> tuple[Pet, Path]:
    path = Path(args.state) if args.state else default_state_path()
    pet = Pet.load(path)
    if pet is None:
        pet = Pet.hatch()
        pet.save(path)
        print(f"No pet found, so one just hatched in {path}.", file=sys.stderr)
    pet.tick()
    return pet, path


def load_config(args) -> DeviceConfig:
    path = Path(args.config) if args.config else default_config_path()
    config = DeviceConfig.load(path)
    for name in ("backend", "width", "height", "fps", "rotate"):
        value = getattr(args, name, None)
        if value is not None:
            setattr(config, name, value)
    return config


def _act(args, action) -> int:
    """Run one action against the saved pet and print the result."""
    pet, path = load_pet(args)
    print(action(pet))
    pet.save(path)
    print(status_text(pet))
    return 0


# -------------------------------------------------------------------- commands

def cmd_hatch(args) -> int:
    path = Path(args.state) if args.state else default_state_path()
    existing = Pet.load(path)
    if existing and existing.alive and not args.force:
        print(f"{existing.name} is still alive in {path}. Use --force to start over.",
              file=sys.stderr)
        return 1
    pet = Pet.hatch(args.name)
    pet.save(path)
    print(f"{pet.name} hatched. Look after it.\n")
    print(status_text(pet))
    return 0


def cmd_status(args) -> int:
    pet, path = load_pet(args)
    pet.save(path)
    print(status_text(pet))
    return 0


def cmd_frame(args) -> int:
    pet, path = load_pet(args)
    pet.save(path)
    config = load_config(args)
    img = render(pet, config.size, frame=args.frame)
    if args.scale > 1:
        img = img.resize((img.width * args.scale, img.height * args.scale))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print(f"Wrote {out} ({img.width}x{img.height}).")
    return 0


def cmd_gif(args) -> int:
    """Render an animation loop sized for the panel.

    This is the route that works today on stock firmware: upload the GIF with
    AULA's own software and the pet lives on the keyboard, refreshed whenever
    you re-run this.
    """
    pet, path = load_pet(args)
    pet.save(path)
    config = load_config(args)
    # Round up to whole animation cycles: a loop cut halfway through can end
    # up as a single repeated frame, which the GIF encoder then flattens.
    wanted = max(1, int(round(args.seconds * config.fps)))
    count = -(-wanted // ANIM_PERIOD) * ANIM_PERIOD
    frames = [render(pet, config.size, frame=i) for i in range(count)]
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:],
                   duration=int(1000 / config.fps), loop=0, optimize=True)
    print(f"Done. Wrote {out}: {count} frames at {config.width}x{config.height} "
          f"({count / config.fps:.1f}s loop).")
    print()
    print("This program only writes the file -- it never touches the keyboard.")
    print("To put the pet on the screen, plug the keyboard in by USB cable and")
    print(f"upload {out.name} using AULA's own software.")
    return 0


def cmd_frames(args) -> int:
    """Write the animation as numbered PNG stills.

    AULA's own software imports pictures, not GIFs -- you add frames to its
    editor one at a time -- so this writes the loop as `pet_000.png`,
    `pet_001.png`, ... ready to be selected together in its file dialog.
    """
    pet, path = load_pet(args)
    pet.save(path)
    config = load_config(args)

    wanted = max(1, int(round(args.seconds * config.fps)))
    count = -(-wanted // ANIM_PERIOD) * ANIM_PERIOD
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []
    for index in range(count):
        frame_path = out_dir / f"{args.prefix}_{index:03d}.png"
        render(pet, config.size, frame=index).save(frame_path)
        written.append(frame_path)

    print(f"Done. Wrote {len(written)} frames to {out_dir} "
          f"at {config.width}x{config.height}:")
    print(f"  {written[0].name} ... {written[-1].name}")
    print()
    print("In AULA's software: New, then Import, then select them all")
    print("(click the first, shift-click the last), then Upload to keyboard.")
    return 0


def cmd_probe(args) -> int:
    from .device import probe
    print(probe())
    return 0


def cmd_config(args) -> int:
    path = Path(args.config) if args.config else default_config_path()
    config = DeviceConfig.load(path)

    for pair in args.set or []:
        if "=" not in pair:
            print(f"--set expects key=value, got {pair!r}", file=sys.stderr)
            return 1
        key, raw = pair.split("=", 1)
        key = key.strip()
        if not hasattr(config, key):
            print(f"unknown setting {key!r}", file=sys.stderr)
            return 1
        setattr(config, key, _parse_value(raw.strip(), getattr(config, key)))

    if args.set or not path.exists():
        saved = config.save(path)
        print(f"Saved {saved}")

    print(f"\n{path}:")
    for key, value in config.to_dict().items():
        if key in ("vendor_id", "product_id") and isinstance(value, int):
            print(f"  {key} = 0x{value:04x}")
        else:
            print(f"  {key} = {value!r}")
    return 0


def _parse_value(raw: str, current):
    """Coerce a command line string to the type the setting already holds."""
    if raw.lower() in ("none", "null", ""):
        return None
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    if isinstance(current, list) or raw.startswith("["):
        import json
        return json.loads(raw)
    if isinstance(current, float):
        return float(raw)
    try:
        return int(raw, 0)  # accepts 0x0c45 as well as 3141
    except ValueError:
        return raw


def cmd_run(args) -> int:
    config = load_config(args)
    path = Path(args.state) if args.state else default_state_path()
    pet = Pet.load(path) or Pet.hatch()

    display_kwargs = {}
    if config.backend == "preview":
        display_kwargs = {"path": Path(args.output or "pet.png"), "scale": args.scale}
    elif config.backend == "window":
        display_kwargs = {"scale": args.scale}

    try:
        display = open_display(config, **display_kwargs)
    except DisplayError as exc:
        print(f"Cannot open the {config.backend} display:\n  {exc}", file=sys.stderr)
        return 2

    keys = Keyboard(enabled=not args.no_keys)
    interval = 1.0 / max(0.5, config.fps)
    frame = 0
    last_save = 0.0
    file_stamp = path.stat().st_mtime if path.exists() else 0.0

    with display, keys:
        if display.banner:
            print(f"aula-pet: {display.banner}")
        if keys.enabled:
            print("keys: " + "  ".join(f"[{k}] {label}" for k, label in KEY_HELP))
        try:
            while True:
                # Another `aula_pet feed` in a second terminal wins: reload
                # whenever the save file changed underneath us.
                if path.exists():
                    stamp = path.stat().st_mtime
                    if stamp > file_stamp:
                        pet = Pet.load(path) or pet
                        file_stamp = stamp

                pet.tick()
                now = time.time()
                for key in keys.pending():
                    if key in ("q", "\x03", "\x04"):
                        return 0
                    message = handle_key(pet, key, now)
                    if message:
                        print(message)
                        pet.save(path)
                        file_stamp = path.stat().st_mtime
                        last_save = now

                display.show(render(pet, config.size, frame=frame, now=now))
                frame += 1

                if now - last_save >= args.save_every:
                    pet.save(path)
                    file_stamp = path.stat().st_mtime
                    last_save = now

                time.sleep(interval)
        except KeyboardInterrupt:
            print()
        finally:
            pet.save(path)
    return 0


def handle_key(pet: Pet, key: str, now: float) -> str:
    actions = {
        "f": lambda: pet.feed("meal", now),
        "s": lambda: pet.feed("snack", now),
        "p": lambda: pet.play(now),
        "c": lambda: pet.clean(now),
        "m": lambda: pet.heal(now),
        "h": lambda: pet.pat(now),
        "z": lambda: pet.wake(now) if pet.asleep else pet.put_to_sleep(now),
    }
    action = actions.get(key.lower())
    return action() if action else ""


class Keyboard:
    """Non-blocking single-key input, when we're attached to a terminal."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled and sys.stdin.isatty()
        self._restore = None
        self._windows = sys.platform == "win32"

    def __enter__(self) -> "Keyboard":
        if self.enabled and not self._windows:
            try:
                import termios
                import tty
                self._fd = sys.stdin.fileno()
                self._restore = termios.tcgetattr(self._fd)
                tty.setcbreak(self._fd)
            except Exception:  # pragma: no cover - not a real terminal
                self.enabled = False
        return self

    def __exit__(self, *exc) -> None:
        if self._restore is not None:
            import termios
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._restore)

    def pending(self) -> list[str]:
        if not self.enabled:
            return []
        if self._windows:  # pragma: no cover - Windows only
            import msvcrt
            out = []
            while msvcrt.kbhit():
                out.append(msvcrt.getwch())
            return out

        import select
        out = []
        while select.select([sys.stdin], [], [], 0)[0]:
            char = sys.stdin.read(1)
            if not char:
                break
            out.append(char)
        return out


# ----------------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aula_pet",
        description="A Tamagotchi-style pet for the AULA F75's screen.")
    parser.add_argument("--state", help="pet save file (default ~/.aula_pet/pet.json)")
    parser.add_argument("--config", help="device config file (default ~/.aula_pet/device.json)")

    subparsers = parser.add_subparsers(dest="command", required=True)

    def screen_options(sub):
        sub.add_argument("--width", type=int, help="panel width in pixels")
        sub.add_argument("--height", type=int, help="panel height in pixels")
        sub.add_argument("--rotate", type=int, choices=[0, 90, 180, 270])
        sub.add_argument("--fps", type=float)
        return sub

    hatch = subparsers.add_parser("hatch", help="start a new pet")
    hatch.add_argument("--name", default="BLOB")
    hatch.add_argument("--force", action="store_true", help="replace a living pet")
    hatch.set_defaults(func=cmd_hatch)

    subparsers.add_parser("status", help="print how the pet is doing").set_defaults(func=cmd_status)

    for name, help_text, action in (
        ("feed", "feed it a meal", lambda pet: pet.feed("meal")),
        ("snack", "feed it a snack", lambda pet: pet.feed("snack")),
        ("play", "play with it", lambda pet: pet.play()),
        ("clean", "clean up the mess", lambda pet: pet.clean()),
        ("heal", "give it medicine", lambda pet: pet.heal()),
        ("sleep", "put it to bed", lambda pet: pet.put_to_sleep()),
        ("wake", "wake it up", lambda pet: pet.wake()),
        ("pat", "give it a pat", lambda pet: pet.pat()),
    ):
        sub = subparsers.add_parser(name, help=help_text)
        sub.set_defaults(func=lambda args, action=action: _act(args, action))

    run = screen_options(subparsers.add_parser("run", help="draw the pet continuously"))
    run.add_argument("--backend", choices=["preview", "window", "terminal", "hid", "serial", "none"])
    run.add_argument("--output", help="file for the preview backend (default pet.png)")
    run.add_argument("--scale", type=int, default=3, help="preview/window magnification")
    run.add_argument("--no-keys", action="store_true", help="don't read keypresses")
    run.add_argument("--save-every", type=float, default=15.0,
                     help="seconds between autosaves (default 15)")
    run.set_defaults(func=cmd_run)

    frame = screen_options(subparsers.add_parser("frame", help="write a single PNG"))
    frame.add_argument("-o", "--output", default="pet.png")
    frame.add_argument("--scale", type=int, default=1)
    frame.add_argument("--frame", type=int, default=0, help="animation frame number")
    frame.set_defaults(backend=None, func=cmd_frame)

    gif = screen_options(subparsers.add_parser(
        "gif", help="write an animated GIF sized for the keyboard screen"))
    gif.add_argument("-o", "--output", default="pet.gif")
    gif.add_argument("--seconds", type=float, default=4.0)
    gif.set_defaults(backend=None, func=cmd_gif)

    frames = screen_options(subparsers.add_parser(
        "frames", help="write the animation as numbered PNGs for AULA's importer"))
    frames.add_argument("-o", "--output", default="frames", help="folder to write into")
    frames.add_argument("--seconds", type=float, default=4.0)
    frames.add_argument("--prefix", default="pet")
    frames.set_defaults(backend=None, func=cmd_frames)

    subparsers.add_parser("probe", help="list HID devices and serial ports").set_defaults(func=cmd_probe)

    config = subparsers.add_parser("config", help="show or change device settings")
    config.add_argument("--set", action="append", metavar="KEY=VALUE")
    config.set_defaults(func=cmd_config)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except DisplayError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
