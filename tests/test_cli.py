"""The command line, driven end to end against a temporary home."""

import json

import pytest
from PIL import Image

from aula_pet import cli, render
from aula_pet.pet import Pet


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("AULA_PET_HOME", str(tmp_path))
    return tmp_path


def run(*args) -> int:
    return cli.main(list(args))


def read_pet(home) -> Pet:
    return Pet.load(home / "pet.json")


def test_hatch_creates_a_save(home, capsys):
    assert run("hatch", "--name", "CED") == 0
    assert read_pet(home).name == "CED"
    assert "hatched" in capsys.readouterr().out


def test_hatch_refuses_to_replace_a_living_pet(home, capsys):
    run("hatch", "--name", "FIRST")
    assert run("hatch", "--name", "SECOND") == 1
    assert read_pet(home).name == "FIRST"
    assert run("hatch", "--name", "SECOND", "--force") == 0
    assert read_pet(home).name == "SECOND"


def test_actions_change_the_saved_pet(home):
    run("hatch", "--name", "CED")
    before = read_pet(home)
    before.fullness = 30
    before.save(home / "pet.json")

    assert run("feed") == 0
    assert read_pet(home).fullness > 30


def test_status_reports_needs(home, capsys):
    run("hatch", "--name", "CED")
    pet = read_pet(home)
    pet.fullness, pet.sick = 5, True
    pet.save(home / "pet.json")

    run("status")
    out = capsys.readouterr().out
    assert "CED" in out and "medicine" in out


def test_status_on_a_missing_save_hatches_one(home, capsys):
    assert run("status") == 0
    assert (home / "pet.json").exists()


def test_frame_writes_a_png_at_the_configured_size(home, tmp_path):
    run("hatch", "--name", "CED")
    out = tmp_path / "shots" / "pet.png"
    assert run("frame", "-o", str(out), "--width", "128", "--height", "64") == 0
    assert Image.open(out).size == (128, 64)


def test_frame_scale_multiplies_the_output(home, tmp_path):
    run("hatch")
    out = tmp_path / "big.png"
    run("frame", "-o", str(out), "--width", "64", "--height", "32", "--scale", "4")
    assert Image.open(out).size == (256, 128)


def test_gif_is_animated_and_panel_sized(home, tmp_path):
    run("hatch")
    out = tmp_path / "pet.gif"
    assert run("gif", "-o", str(out), "--seconds", "1", "--fps", "4",
               "--width", "96", "--height", "48") == 0
    gif = Image.open(out)
    assert gif.size == (96, 48)
    # Short requests are rounded up to a whole animation cycle, so the loop
    # always moves instead of collapsing into one still frame. (Pillow merges
    # runs of identical frames, so the file holds fewer frames than were
    # rendered -- it just has to hold more than one.)
    assert gif.n_frames > 1

    total_ms = 0
    for index in range(gif.n_frames):
        gif.seek(index)
        total_ms += gif.info["duration"]
    assert total_ms == pytest.approx(render.ANIM_PERIOD / 4 * 1000, abs=100)


def test_config_writes_and_shows_settings(home, capsys):
    assert run("config", "--set", "width=320", "--set", "vendor_id=0x0c45",
               "--set", "confirmed=true") == 0
    saved = json.loads((home / "device.json").read_text())
    assert saved["width"] == 320
    assert saved["vendor_id"] == 0x0C45
    assert saved["confirmed"] is True
    assert "0x0c45" in capsys.readouterr().out


def test_config_rejects_nonsense(home, capsys):
    assert run("config", "--set", "width") == 1
    assert run("config", "--set", "nope=1") == 1


def test_config_clears_values_with_none(home):
    run("config", "--set", "port=/dev/ttyUSB0")
    run("config", "--set", "port=none")
    assert json.loads((home / "device.json").read_text())["port"] is None


def test_cli_overrides_beat_the_config_file(home):
    run("config", "--set", "width=320", "--set", "height=240")
    args = cli.build_parser().parse_args(["frame", "--width", "64"])
    config = cli.load_config(args)
    assert config.size == (64, 240)


def test_run_refuses_an_unconfirmed_hid_device(home, capsys):
    run("hatch")
    assert run("run", "--backend", "hid") == 2
    assert "not confirmed" in capsys.readouterr().err


def test_keys_map_to_actions(home):
    pet = Pet.hatch("CED", now=0)
    pet.fullness = 40
    assert cli.handle_key(pet, "f", 0)
    assert pet.fullness == 70
    assert cli.handle_key(pet, "z", 0) and pet.asleep
    assert cli.handle_key(pet, "z", 0) and not pet.asleep
    assert cli.handle_key(pet, "!", 0) == ""


def test_status_text_covers_a_dead_pet():
    pet = Pet.hatch("CED", now=0)
    pet.alive, pet.death_cause = False, "HUNGER"
    assert "gone" in cli.status_text(pet)


def test_frames_writes_numbered_pngs_for_aulas_importer(home, tmp_path):
    """AULA's software imports pictures, not GIFs, so frames must be stills."""
    run("hatch")
    out = tmp_path / "frames"
    assert run("frames", "-o", str(out), "--seconds", "1", "--fps", "4",
               "--width", "96", "--height", "48") == 0

    written = sorted(out.glob("pet_*.png"))
    assert len(written) == render.ANIM_PERIOD
    assert written[0].name == "pet_000.png"
    assert written[-1].name == f"pet_{render.ANIM_PERIOD - 1:03d}.png"
    assert all(Image.open(f).size == (96, 48) for f in written)


def test_frames_prefix_is_configurable(home, tmp_path):
    run("hatch")
    out = tmp_path / "frames"
    run("frames", "-o", str(out), "--prefix", "pwet", "--width", "64", "--height", "32")
    assert (out / "pwet_000.png").exists()
