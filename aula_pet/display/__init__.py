"""Where a rendered frame ends up."""

from __future__ import annotations

from .base import Display, DisplayError, NullDisplay


def open_display(config, **kwargs) -> Display:
    """Build the backend named by `config.backend`."""
    backend = (config.backend or "preview").lower()

    if backend == "none":
        return NullDisplay(config)
    if backend == "preview":
        from .preview import PreviewDisplay
        return PreviewDisplay(config, **kwargs)
    if backend == "window":
        from .preview import WindowDisplay
        return WindowDisplay(config, **kwargs)
    if backend == "terminal":
        from .terminal import TerminalDisplay
        return TerminalDisplay(config, **kwargs)
    if backend == "hid":
        from .hid import HidDisplay
        return HidDisplay(config)
    if backend == "serial":
        from .serial_screen import SerialDisplay
        return SerialDisplay(config)

    raise DisplayError(
        f"unknown backend {config.backend!r}; expected one of "
        "none, preview, window, terminal, hid, serial"
    )


__all__ = ["Display", "DisplayError", "NullDisplay", "open_display"]
