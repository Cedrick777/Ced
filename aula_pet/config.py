"""Screen settings, kept in a file you can edit rather than baked into code.

The AULA F75's panel geometry and its screen protocol are not publicly
documented, so every value that depends on the hardware lives here where it
can be corrected without touching the game.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

#: Best guess for the F75's TFT: a ~1.3" landscape panel. Confirm it against
#: the GIF size AULA's own software produces and correct it if it differs --
#: nothing else in the program depends on this number.
DEFAULT_SIZE = (240, 135)

#: SONiX controller used by AULA's screen keyboards (F75 / F75 MAX / L99).
AULA_VENDOR_ID = 0x0C45
AULA_PRODUCT_ID = 0x800A

#: The L99 exposes its screen as a serial device on this id; worth probing for.
AULA_SCREEN_SERIAL = (0xEEEF, 0x268A)


def default_config_path() -> Path:
    root = os.environ.get("AULA_PET_HOME")
    base = Path(root).expanduser() if root else Path.home() / ".aula_pet"
    return base / "device.json"


@dataclass
class DeviceConfig:
    """How to draw, and where to send the result."""

    # --- screen ---------------------------------------------------------
    width: int = DEFAULT_SIZE[0]
    height: int = DEFAULT_SIZE[1]
    rotate: int = 0                      # degrees, multiples of 90
    fps: float = 4.0

    # --- where frames go ------------------------------------------------
    backend: str = "preview"             # preview | window | terminal | hid | serial | none

    # --- hid transport --------------------------------------------------
    vendor_id: int = AULA_VENDOR_ID
    product_id: int = AULA_PRODUCT_ID
    usage_page: int | None = None        # narrows which interface to open
    usage: int | None = None
    interface: int | None = None
    report_id: int | None = 0
    chunk_size: int = 64
    header: str = "aula"                 # aula | none
    refresh: list[int] | None = None     # feature report sent after a frame

    # --- serial transport -----------------------------------------------
    port: str | None = None
    baudrate: int = 115200

    # --- pixels ---------------------------------------------------------
    pixel_format: str = "jpeg"           # jpeg | rgb565 | rgb565be | rgb888
    jpeg_quality: int = 85

    # --- safety ---------------------------------------------------------
    #: Writing unverified reports to keyboard firmware is not something to do
    #: by accident, so the hid/serial backends refuse until this is set true.
    confirmed: bool = False

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DeviceConfig":
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown config keys: {', '.join(sorted(unknown))}")
        return cls(**data)

    @classmethod
    def load(cls, path: Path | None = None) -> "DeviceConfig":
        path = Path(path) if path else default_config_path()
        if not path.exists():
            return cls()
        return cls.from_dict(json.loads(path.read_text()))

    def save(self, path: Path | None = None) -> Path:
        path = Path(path) if path else default_config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n")
        return path
