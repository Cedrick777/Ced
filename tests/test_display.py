"""Display backends, including a fake keyboard for the HID transport."""

import sys
import types

import pytest
from PIL import Image

from aula_pet import protocol
from aula_pet.config import DeviceConfig
from aula_pet.display import DisplayError, open_display
from aula_pet.display.base import NullDisplay
from aula_pet.display.preview import PreviewDisplay
from aula_pet.display.terminal import TerminalDisplay


@pytest.fixture
def frame():
    return Image.new("RGB", (240, 135), (10, 120, 200))


# ------------------------------------------------------------------- factory

def test_factory_builds_each_offline_backend():
    assert isinstance(open_display(DeviceConfig(backend="none")), NullDisplay)
    assert isinstance(open_display(DeviceConfig(backend="preview")), PreviewDisplay)
    assert isinstance(open_display(DeviceConfig(backend="terminal")), TerminalDisplay)


def test_factory_rejects_an_unknown_backend():
    with pytest.raises(DisplayError, match="unknown backend"):
        open_display(DeviceConfig(backend="telepathy"))


# ------------------------------------------------------------------- offline

def test_preview_writes_a_png(tmp_path, frame):
    out = tmp_path / "shots" / "pet.png"
    with open_display(DeviceConfig(), path=out, scale=2) as display:
        display.show(frame)
    assert Image.open(out).size == (480, 270)


def test_preview_replaces_the_file_each_frame(tmp_path, frame):
    out = tmp_path / "pet.png"
    display = PreviewDisplay(DeviceConfig(), path=out)
    display.show(frame)
    display.show(Image.new("RGB", (240, 135), (255, 0, 0)))
    assert list(tmp_path.iterdir()) == [out]      # no temp files left behind
    assert Image.open(out).getpixel((0, 0)) == (255, 0, 0)


def test_frames_are_resized_to_the_panel(tmp_path):
    out = tmp_path / "pet.png"
    display = PreviewDisplay(DeviceConfig(width=64, height=32), path=out)
    display.show(Image.new("RGB", (240, 135), (0, 0, 0)))
    assert Image.open(out).size == (64, 32)


def test_rotation_swaps_the_axes(frame):
    display = NullDisplay(DeviceConfig(rotate=90))
    assert display.prepare(frame).size == (135, 240)


def test_terminal_output_is_half_blocks(frame):
    display = TerminalDisplay(DeviceConfig(), columns=40)
    text = display.to_text(frame)
    lines = text.split("\n")
    assert len(lines) == 11                      # 40 cols wide, 2 rows per line
    assert all(line.count("▀") == 40 for line in lines)
    assert "\x1b[38;2;" in lines[0]


# ------------------------------------------------------------------ hid path

class FakeHidDevice:
    def __init__(self):
        self.writes = []
        self.features = []
        self.opened = None
        self.closed = False

    def open_path(self, path):
        self.opened = path

    def set_nonblocking(self, value):
        pass

    def write(self, data):
        self.writes.append(bytes(data))
        return len(data)

    def send_feature_report(self, data):
        self.features.append(bytes(data))
        return len(data)

    def error(self):
        return "fake failure"

    def close(self):
        self.closed = True


@pytest.fixture
def fake_hid(monkeypatch):
    """Stand in for the hidapi bindings so the transport can be tested."""
    device = FakeHidDevice()
    module = types.ModuleType("hid")
    module.enumerate = lambda vid=0, pid=0: [
        {"vendor_id": 0x0C45, "product_id": 0x800A, "interface_number": 0,
         "usage_page": 1, "usage": 6, "path": b"/dev/kbd0",
         "product_string": "AULA F75 keyboard"},
        {"vendor_id": 0x0C45, "product_id": 0x800A, "interface_number": 1,
         "usage_page": 0xFF00, "usage": 1, "path": b"/dev/kbd1",
         "product_string": "AULA F75 vendor"},
    ]
    module.device = lambda: device
    monkeypatch.setitem(sys.modules, "hid", module)
    return device


def _config(**kwargs):
    base = dict(backend="hid", confirmed=True, width=8, height=4,
                pixel_format="rgb565", chunk_size=64, report_id=0)
    base.update(kwargs)
    return DeviceConfig(**base)


def test_hid_refuses_to_write_until_confirmed(fake_hid):
    with pytest.raises(DisplayError, match="not confirmed"):
        open_display(_config(confirmed=False))
    assert fake_hid.opened is None


def test_hid_picks_the_interface_the_config_asks_for(fake_hid):
    display = open_display(_config(usage_page=0xFF00))
    assert fake_hid.opened == b"/dev/kbd1"
    assert "AULA F75 vendor" in display.banner


def test_hid_reports_when_no_interface_matches(fake_hid):
    with pytest.raises(DisplayError, match="no HID interface matched"):
        open_display(_config(interface=7))


def test_hid_reports_when_the_keyboard_is_missing(fake_hid, monkeypatch):
    monkeypatch.setattr(sys.modules["hid"], "enumerate", lambda vid=0, pid=0: [])
    with pytest.raises(DisplayError, match="Is the keyboard plugged in"):
        open_display(_config())


def test_hid_sends_header_then_payload_in_padded_chunks(fake_hid, frame):
    display = open_display(_config())
    display.show(frame)

    assert all(len(packet) == 64 for packet in fake_hid.writes)
    assert all(packet[0] == 0 for packet in fake_hid.writes)

    stream = b"".join(packet[1:] for packet in fake_hid.writes)
    assert stream.startswith(protocol.AULA_MAGIC)
    payload_len = 8 * 4 * 2                       # 8x4 pixels, rgb565
    assert stream[:protocol.AULA_HEADER_LEN] == protocol.aula_header(8, 4, payload_len)
    assert len(stream) >= protocol.AULA_HEADER_LEN + payload_len


def test_hid_can_skip_the_header(fake_hid, frame):
    display = open_display(_config(header="none"))
    display.show(frame)
    stream = b"".join(packet[1:] for packet in fake_hid.writes)
    assert not stream.startswith(protocol.AULA_MAGIC)


def test_hid_sends_the_refresh_report_when_configured(fake_hid, frame):
    display = open_display(_config(refresh=[0x00, 0x05, 0x01]))
    display.show(frame)
    assert fake_hid.features == [bytes((0x00, 0x05, 0x01))]


def test_hid_raises_when_a_write_fails(fake_hid, frame, monkeypatch):
    display = open_display(_config())
    monkeypatch.setattr(fake_hid, "write", lambda data: -1)
    with pytest.raises(DisplayError, match="fake failure"):
        display.show(frame)


def test_hid_closes_the_device(fake_hid, frame):
    with open_display(_config()) as display:
        display.show(frame)
    assert fake_hid.closed


# ------------------------------------------------------------------- probing

def test_probe_names_the_vendor_interfaces_it_finds(fake_hid, monkeypatch):
    """The screen lives on a vendor usage page, so probe should point there."""
    from aula_pet import device

    monkeypatch.setattr(sys.modules["hid"], "enumerate", lambda vid=0, pid=0: [
        {"vendor_id": 0x0C45, "product_id": 0x800A, "interface_number": 0,
         "usage_page": 0x0001, "usage": 6, "path": b"/kbd", "product_string": "AULA F75Max"},
        {"vendor_id": 0x0C45, "product_id": 0x800A, "interface_number": 2,
         "usage_page": 0xFF68, "usage": 0x61, "path": b"/v1", "product_string": "AULA F75Max"},
        {"vendor_id": 0x0C45, "product_id": 0x800A, "interface_number": 3,
         "usage_page": 0xFF13, "usage": 0x01, "path": b"/v2", "product_string": "AULA F75Max"},
    ])

    candidates = device.screen_candidates()
    assert [entry["interface_number"] for entry in candidates] == [2, 3]

    text = device.probe()
    assert "interface=2  usage_page=0xff68" in text
    assert "interface=3  usage_page=0xff13" in text
    # The plain keyboard interface is not a screen candidate.
    assert "usage_page=0x0001" not in text


def test_probe_says_what_to_check_when_nothing_is_found(fake_hid, monkeypatch):
    from aula_pet import device
    monkeypatch.setattr(sys.modules["hid"], "enumerate", lambda vid=0, pid=0: [])
    text = device.probe()
    assert "None was found" in text
    assert "just power" in text
