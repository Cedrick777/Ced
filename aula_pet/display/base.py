"""What every display backend has to provide."""

from __future__ import annotations

from PIL import Image


class Display:
    """A place to put frames. Backends override `show`."""

    #: Human-readable note printed when the display opens.
    banner = ""

    def __init__(self, config):
        self.config = config

    @property
    def size(self) -> tuple[int, int]:
        return self.config.size

    def prepare(self, img: Image.Image) -> Image.Image:
        """Rotate and resize a frame to what the panel actually wants."""
        if self.config.rotate:
            img = img.rotate(-self.config.rotate % 360, expand=True)
        if img.size != self.size and not self.config.rotate:
            img = img.resize(self.size, Image.NEAREST)
        return img

    def show(self, img: Image.Image) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass

    def __enter__(self) -> "Display":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


class NullDisplay(Display):
    """Renders and throws away -- useful for testing the loop itself."""

    banner = "frames are being rendered and discarded (backend: none)"

    def show(self, img: Image.Image) -> None:
        self.prepare(img)


class DisplayError(RuntimeError):
    """Raised when a backend can't reach its hardware."""
