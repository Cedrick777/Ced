"""Turning a frame into bytes a screen will accept.

Two things live here: pixel encoders (RGB565 / raw RGB / JPEG) and the AULA
frame header. The header layout is the one documented for the L99 -- the
touchscreen sibling of the F75, same SONiX silicon and the same
`12 34 56 78` signature. It is a *starting point* for the F75, not a
confirmed fact: see `docs/protocol.md` for how to check it against your own
keyboard before enabling writes.
"""

from __future__ import annotations

import io
import struct

from PIL import Image

AULA_MAGIC = bytes((0x12, 0x34, 0x56, 0x78))
AULA_CMD_IMAGE = 0x02
AULA_HEADER_LEN = 64


def encode_rgb565(img: Image.Image, big_endian: bool = False) -> bytes:
    """Pack an image as 16-bit 5-6-5 colour, the usual format for small TFTs."""
    raw = img.convert("RGB").tobytes()
    out = bytearray(len(raw) // 3 * 2)
    for index in range(0, len(raw), 3):
        red, green, blue = raw[index], raw[index + 1], raw[index + 2]
        packed = ((red & 0xF8) << 8) | ((green & 0xFC) << 3) | (blue >> 3)
        high, low = packed >> 8, packed & 0xFF
        at = index // 3 * 2
        out[at], out[at + 1] = (high, low) if big_endian else (low, high)
    return bytes(out)


def encode_rgb888(img: Image.Image) -> bytes:
    return img.convert("RGB").tobytes()


def encode_jpeg(img: Image.Image, quality: int = 85) -> bytes:
    buffer = io.BytesIO()
    img.convert("RGB").save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


ENCODERS = {
    "rgb565": lambda img, cfg: encode_rgb565(img),
    "rgb565be": lambda img, cfg: encode_rgb565(img, big_endian=True),
    "rgb888": lambda img, cfg: encode_rgb888(img),
    "jpeg": lambda img, cfg: encode_jpeg(img, cfg.jpeg_quality),
}


def encode(img: Image.Image, config) -> bytes:
    try:
        return ENCODERS[config.pixel_format](img, config)
    except KeyError:
        raise ValueError(
            f"unknown pixel_format {config.pixel_format!r}; "
            f"expected one of {', '.join(sorted(ENCODERS))}"
        ) from None


def aula_header(width: int, height: int, payload_len: int,
                command: int = AULA_CMD_IMAGE) -> bytes:
    """The 64-byte header AULA's screens expect in front of image data.

        00-03  12 34 56 78     magic
        04     02              command (push image)
        05-07  00 00 00        padding
        08-11  height, uint32 little-endian
        12-15  width,  uint32 little-endian
        16-55  zeroes
        56-59  02 00 00 00     constant, purpose unknown
        60-63  payload length, uint32 little-endian
    """
    header = bytearray(AULA_HEADER_LEN)
    header[0:4] = AULA_MAGIC
    header[4] = command
    struct.pack_into("<I", header, 8, height)
    struct.pack_into("<I", header, 12, width)
    struct.pack_into("<I", header, 56, 2)
    struct.pack_into("<I", header, 60, payload_len)
    return bytes(header)


def chunks(payload: bytes, size: int, report_id: int | None = None,
           pad: bool = True) -> list[bytes]:
    """Split a payload into HID-report-sized writes.

    hidapi wants the report id as the first byte of every write (0 when the
    device uses unnumbered reports), and most firmware expects every packet to
    be exactly the report size, so short tails are zero padded.
    """
    if size <= 0:
        raise ValueError("chunk size must be positive")
    body = size if report_id is None else size - 1
    if body <= 0:
        raise ValueError("chunk size leaves no room for the report id")

    out = []
    for start in range(0, len(payload), body):
        piece = payload[start:start + body]
        if pad and len(piece) < body:
            piece = piece + bytes(body - len(piece))
        out.append(piece if report_id is None else bytes((report_id,)) + piece)
    return out
