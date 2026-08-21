"""Pushing frames to the keyboard over USB HID.

The framing is driven entirely by `DeviceConfig`, because the F75's screen
protocol has not been published. What is known (see `docs/protocol.md`):

  * The keyboard enumerates as SONiX 0c45:800a.
  * AULA's screens take a 64-byte header starting `12 34 56 78`, then a JPEG.
  * The panel only redraws once a follow-up SET_REPORT arrives.

Everything above is documented for the L99, the F75's touchscreen sibling, and
is a hypothesis for the F75 until you confirm it with a capture. Because
writing invented reports at keyboard firmware is a good way to have a bad
afternoon, this backend refuses to send anything until `confirmed` is set to
true in the config file.
"""

from __future__ import annotations

from PIL import Image

from .. import protocol
from .base import Display, DisplayError

CONFIRM_HINT = (
    "The F75 screen protocol is not confirmed, so writing to the keyboard is\n"
    "  disabled by default. Run `python -m aula_pet probe` to inspect your\n"
    "  device, read docs/protocol.md, then set \"confirmed\": true in the\n"
    "  config file once you know the framing is right for your keyboard."
)


def _import_hid():
    try:
        import hid
    except ImportError as exc:
        raise DisplayError(
            "the hid backend needs the hidapi bindings: pip install hidapi"
        ) from exc
    return hid


def enumerate_devices(vendor_id: int = 0, product_id: int = 0) -> list[dict]:
    """Every HID interface the OS will show us, newest bindings or old."""
    hid = _import_hid()
    return list(hid.enumerate(vendor_id, product_id))


def find_interface(config) -> dict:
    """Pick the interface matching the config's vid/pid/usage filters."""
    candidates = enumerate_devices(config.vendor_id, config.product_id)
    if not candidates:
        raise DisplayError(
            f"no HID device with vid=0x{config.vendor_id:04x} "
            f"pid=0x{config.product_id:04x}. Is the keyboard plugged in with "
            f"the USB cable? (Wireless modes don't carry screen data.)"
        )

    def matches(entry: dict) -> bool:
        for key in ("usage_page", "usage", "interface"):
            wanted = getattr(config, key if key != "interface" else "interface")
            if wanted is None:
                continue
            found = entry.get("interface_number" if key == "interface" else key)
            if found != wanted:
                return False
        return True

    picked = [entry for entry in candidates if matches(entry)]
    if not picked:
        raise DisplayError(
            "no HID interface matched the usage_page/usage/interface filters "
            "in your config. Run `python -m aula_pet probe` to see the real "
            "values for your keyboard."
        )
    return picked[0]


class HidDisplay(Display):
    """Sends each frame as a header plus chunked HID output reports."""

    def __init__(self, config):
        super().__init__(config)
        if not config.confirmed:
            raise DisplayError(CONFIRM_HINT)

        hid = _import_hid()
        self.entry = find_interface(config)
        self.device = hid.device()
        self.device.open_path(self.entry["path"])
        self.device.set_nonblocking(0)
        product = self.entry.get("product_string") or "?"
        self.banner = f"connected to {product} at {self.entry['path']!r}"

    def frame_bytes(self, img: Image.Image) -> bytes:
        """The full byte stream for one frame, header included."""
        payload = protocol.encode(self.prepare(img), self.config)
        if self.config.header == "aula":
            width, height = self.size
            return protocol.aula_header(width, height, len(payload)) + payload
        return payload

    def show(self, img: Image.Image) -> None:
        data = self.frame_bytes(img)
        for packet in protocol.chunks(data, self.config.chunk_size,
                                      self.config.report_id):
            written = self.device.write(packet)
            if written < 0:
                raise DisplayError(f"HID write failed: {self.device.error()}")
        if self.config.refresh:
            self.device.send_feature_report(bytes(self.config.refresh))

    def close(self) -> None:
        try:
            self.device.close()
        except Exception:  # pragma: no cover - device already unplugged
            pass
