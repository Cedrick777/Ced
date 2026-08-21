"""Device config file handling."""

import json

import pytest

from aula_pet.config import DEFAULT_SIZE, DeviceConfig


def test_defaults_describe_a_screen():
    config = DeviceConfig()
    assert config.size == DEFAULT_SIZE
    assert config.backend == "preview"
    # Writing to keyboard firmware is opt-in, never the default.
    assert config.confirmed is False


def test_missing_file_gives_defaults(tmp_path):
    assert DeviceConfig.load(tmp_path / "nope.json") == DeviceConfig()


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "sub" / "device.json"
    config = DeviceConfig(width=320, height=240, backend="hid", confirmed=True)
    config.save(path)
    assert json.loads(path.read_text())["width"] == 320
    assert DeviceConfig.load(path) == config


def test_unknown_keys_are_reported(tmp_path):
    path = tmp_path / "device.json"
    path.write_text(json.dumps({"width": 100, "wdith": 200}))
    with pytest.raises(ValueError, match="wdith"):
        DeviceConfig.load(path)
