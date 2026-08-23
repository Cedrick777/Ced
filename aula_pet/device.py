"""Finding the keyboard, and reporting what it looks like from here.

`probe` is the first thing to run on a new machine: it lists every HID
interface and serial port, marks the ones that look like an AULA screen
keyboard, and prints the values to copy into the config file.
"""

from __future__ import annotations

from .config import AULA_PRODUCT_ID, AULA_SCREEN_SERIAL, AULA_VENDOR_ID


def _fmt(value) -> str:
    return "-" if value is None else str(value)


def hid_report() -> list[str]:
    lines: list[str] = []
    try:
        from .display.hid import enumerate_devices
        devices = enumerate_devices()
    except Exception as exc:
        return [f"  HID scan unavailable: {exc}"]

    if not devices:
        return ["  no HID devices visible (on Linux this usually means "
                "permissions -- try sudo, or add a udev rule)"]

    devices.sort(key=lambda d: (d.get("vendor_id", 0), d.get("product_id", 0),
                                d.get("interface_number") or 0))
    lines.append(f"  {'VID:PID':<12} {'IF':>3} {'usage_page':>11} {'usage':>6}  product")
    for entry in devices:
        vid, pid = entry.get("vendor_id", 0), entry.get("product_id", 0)
        mark = " <-- AULA screen keyboard" if (vid, pid) == (AULA_VENDOR_ID, AULA_PRODUCT_ID) else ""
        lines.append(
            f"  {vid:04x}:{pid:04x}   "
            f"{_fmt(entry.get('interface_number')):>3} "
            f"{_fmt(entry.get('usage_page')):>11} "
            f"{_fmt(entry.get('usage')):>6}  "
            f"{(entry.get('product_string') or '?')}{mark}"
        )
        if mark:
            lines.append(f"      path: {entry.get('path')!r}")
    return lines


def serial_report() -> list[str]:
    try:
        from .display.serial_screen import list_serial_ports
        ports = list_serial_ports()
    except Exception as exc:
        return [f"  serial scan unavailable: {exc}"]

    if not ports:
        return ["  no serial ports found"]

    lines = []
    for port in ports:
        vid = f"{port.vid:04x}" if port.vid is not None else "----"
        pid = f"{port.pid:04x}" if port.pid is not None else "----"
        mark = " <-- AULA screen (serial)" if (port.vid, port.pid) == AULA_SCREEN_SERIAL else ""
        lines.append(f"  {port.device:<20} {vid}:{pid}  {port.description}{mark}")
    return lines


def screen_candidates() -> list[dict]:
    """AULA interfaces on a vendor-defined usage page.

    Usage pages from 0xff00 up are vendor-defined: that's where a keyboard puts
    anything that isn't keystrokes, media keys or a mouse -- so the screen is
    almost certainly on one of these, not on the plain keyboard interface.
    """
    try:
        from .display.hid import enumerate_devices
        devices = enumerate_devices(AULA_VENDOR_ID, AULA_PRODUCT_ID)
    except Exception:
        return []
    return [entry for entry in devices if (entry.get("usage_page") or 0) >= 0xFF00]


def probe() -> str:
    out = ["USB HID interfaces", *hid_report(), "", "Serial ports", *serial_report(), ""]
    out.append("Next steps")

    candidates = screen_candidates()
    if candidates:
        out.append("  * Vendor-defined interfaces on your keyboard -- the screen is")
        out.append("    almost certainly one of these:")
        for entry in candidates:
            interface = entry.get("interface_number")
            page, usage = entry.get("usage_page"), entry.get("usage")
            out.append(f"        interface={interface}  usage_page=0x{page:04x}  usage=0x{usage:02x}")
        first = candidates[0]
        out.append("    Point the config at one of them with, for example:")
        out.append(f"        python -m aula_pet config --set interface={first.get('interface_number')} "
                   f"--set usage_page=0x{first.get('usage_page'):04x}")
    else:
        out.append(f"  * The AULA screen keyboards report as "
                   f"{AULA_VENDOR_ID:04x}:{AULA_PRODUCT_ID:04x} (SONiX). None was found:")
        out.append("    plug the keyboard in with the USB cable -- wireless modes do not")
        out.append("    carry screen data -- and check the cable carries data, not just power.")

    out += [
        "  * Read docs/protocol.md before turning on writes; until the framing",
        "    is confirmed for your keyboard, use `gif` and upload through AULA's",
        "    own software instead.",
    ]
    return "\n".join(out)
