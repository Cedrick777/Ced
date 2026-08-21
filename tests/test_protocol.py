"""Frame encoding and the AULA packet header."""

import struct

import pytest
from PIL import Image

from aula_pet import protocol
from aula_pet.config import DeviceConfig


@pytest.fixture
def img():
    return Image.new("RGB", (4, 2), (255, 0, 0))


def test_rgb565_packs_two_bytes_per_pixel(img):
    data = protocol.encode_rgb565(img)
    assert len(data) == 4 * 2 * 2
    assert struct.unpack("<H", data[:2])[0] == 0xF800   # pure red


def test_rgb565_endianness_swaps_the_bytes(img):
    little = protocol.encode_rgb565(img)
    big = protocol.encode_rgb565(img, big_endian=True)
    assert little[:2] == big[:2][::-1]


def test_rgb888_is_three_bytes_per_pixel(img):
    assert len(protocol.encode_rgb888(img)) == 4 * 2 * 3


def test_jpeg_has_a_jpeg_header(img):
    assert protocol.encode_jpeg(img).startswith(b"\xff\xd8\xff")


def test_encode_dispatches_on_the_config(img):
    config = DeviceConfig(pixel_format="rgb565")
    assert protocol.encode(img, config) == protocol.encode_rgb565(img)


def test_unknown_pixel_format_is_a_clear_error(img):
    with pytest.raises(ValueError, match="unknown pixel_format"):
        protocol.encode(img, DeviceConfig(pixel_format="rgb999"))


def test_header_layout_matches_the_documented_frame():
    header = protocol.aula_header(240, 135, 4321)
    assert len(header) == protocol.AULA_HEADER_LEN
    assert header[:4] == protocol.AULA_MAGIC
    assert header[4] == protocol.AULA_CMD_IMAGE
    assert struct.unpack_from("<I", header, 8)[0] == 135      # height first
    assert struct.unpack_from("<I", header, 12)[0] == 240     # then width
    assert struct.unpack_from("<I", header, 56)[0] == 2
    assert struct.unpack_from("<I", header, 60)[0] == 4321
    assert header[16:56] == bytes(40)


def test_chunks_prefix_the_report_id_and_pad_the_tail():
    packets = protocol.chunks(b"a" * 100, size=64, report_id=0)
    assert len(packets) == 2
    assert all(len(p) == 64 for p in packets)
    assert all(p[0] == 0 for p in packets)
    assert packets[1][1:38] == b"a" * 37
    assert packets[1][38:] == bytes(26)


def test_chunks_without_a_report_id_use_the_whole_packet():
    packets = protocol.chunks(b"a" * 64, size=64, report_id=None)
    assert len(packets) == 1 and len(packets[0]) == 64


def test_chunks_can_leave_the_tail_short():
    packets = protocol.chunks(b"abc", size=64, report_id=None, pad=False)
    assert packets == [b"abc"]


def test_chunks_reject_impossible_sizes():
    with pytest.raises(ValueError):
        protocol.chunks(b"abc", size=0)
    with pytest.raises(ValueError):
        protocol.chunks(b"abc", size=1, report_id=0)


def test_a_whole_frame_round_trips_through_chunks(img):
    config = DeviceConfig(width=4, height=2, pixel_format="rgb565")
    payload = protocol.encode(img, config)
    frame = protocol.aula_header(4, 2, len(payload)) + payload
    rebuilt = b"".join(p[1:] for p in protocol.chunks(frame, 64, 0))
    assert rebuilt[:len(frame)] == frame
