"""Pushing frames to a screen that shows up as a serial port.

AULA's L99 exposes its panel this way (as EEEF:268A) rather than over HID. If
`probe` finds a serial device appearing alongside your keyboard, this is the
backend to try.
"""

from __future__ import annotations

from PIL import Image

from .. import protocol
from ..config import AULA_SCREEN_SERIAL
from .base import Display, DisplayError
from .hid import CONFIRM_HINT


def _import_serial():
    try:
        import serial
        import serial.tools.list_ports as list_ports
    except ImportError as exc:
        raise DisplayError(
            "the serial backend needs pyserial: pip install pyserial"
        ) from exc
    return serial, list_ports


def list_serial_ports() -> list:
    _, list_ports = _import_serial()
    return list(list_ports.comports())


def find_port(config) -> str:
    if config.port:
        return config.port
    vid, pid = AULA_SCREEN_SERIAL
    for port in list_serial_ports():
        if port.vid == vid and port.pid == pid:
            return port.device
    raise DisplayError(
        "no AULA screen serial port found. Run `python -m aula_pet probe` and "
        'set "port" in the config to the right device.'
    )


class SerialDisplay(Display):
    def __init__(self, config):
        super().__init__(config)
        if not config.confirmed:
            raise DisplayError(CONFIRM_HINT)
        serial, _ = _import_serial()
        self.port_name = find_port(config)
        self.port = serial.Serial(self.port_name, config.baudrate, timeout=1)
        self.banner = f"connected to screen on {self.port_name}"

    def frame_bytes(self, img: Image.Image) -> bytes:
        payload = protocol.encode(self.prepare(img), self.config)
        if self.config.header == "aula":
            width, height = self.size
            return protocol.aula_header(width, height, len(payload)) + payload
        return payload

    def show(self, img: Image.Image) -> None:
        self.port.write(self.frame_bytes(img))
        self.port.flush()

    def close(self) -> None:
        try:
            self.port.close()
        except Exception:  # pragma: no cover
            pass
