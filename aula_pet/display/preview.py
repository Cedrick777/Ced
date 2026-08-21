"""Backends that don't need the keyboard: a PNG on disk, or a desktop window."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PIL import Image

from .base import Display, DisplayError


class PreviewDisplay(Display):
    """Writes every frame to a PNG, replacing it atomically.

    Handy for watching the pet in an image viewer that reloads, and for the
    `frame` command that just wants one picture.
    """

    def __init__(self, config, path: Path | None = None, scale: int = 1):
        super().__init__(config)
        self.path = Path(path or "pet.png")
        self.scale = max(1, scale)
        self.banner = f"writing frames to {self.path}"

    def show(self, img: Image.Image) -> None:
        img = self.prepare(img)
        if self.scale > 1:
            img = img.resize((img.width * self.scale, img.height * self.scale),
                             Image.NEAREST)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".png")
        os.close(handle)
        img.save(tmp, format="PNG")
        os.replace(tmp, self.path)


class WindowDisplay(Display):
    """A live tkinter window at the panel's real aspect ratio."""

    def __init__(self, config, scale: int = 3):
        super().__init__(config)
        try:
            import tkinter
            from PIL import ImageTk
        except ImportError as exc:  # pragma: no cover - depends on the OS build
            raise DisplayError(
                "the window backend needs tkinter (apt install python3-tk, or "
                "use --backend preview)"
            ) from exc

        self._tk, self._imagetk = tkinter, ImageTk
        self.scale = max(1, scale)
        self.root = tkinter.Tk()
        self.root.title("aula-pet")
        self.root.resizable(False, False)
        self.label = tkinter.Label(self.root, borderwidth=0)
        self.label.pack()
        self._photo = None
        self.banner = "preview window open"

    def show(self, img: Image.Image) -> None:
        img = self.prepare(img)
        img = img.resize((img.width * self.scale, img.height * self.scale), Image.NEAREST)
        self._photo = self._imagetk.PhotoImage(img)
        self.label.configure(image=self._photo)
        self.root.update_idletasks()
        self.root.update()

    def close(self) -> None:
        try:
            self.root.destroy()
        except Exception:  # pragma: no cover - window already gone
            pass
