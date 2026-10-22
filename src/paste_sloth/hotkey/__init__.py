"""Global Ctrl+Space+V listeners."""

from __future__ import annotations

import sys
from typing import Callable, Protocol


class Hotkey(Protocol):
    def run(self) -> None: ...

    def paste(self) -> None: ...

    def stop(self) -> None: ...


def create_hotkey(on_trigger: Callable[[], None], paste_keys: str) -> Hotkey:
    if sys.platform == "linux":
        from paste_sloth.hotkey.linux_evdev import LinuxEvdevHotkey

        return LinuxEvdevHotkey(on_trigger, paste_keys)
    if sys.platform in ("win32", "darwin"):
        from paste_sloth.hotkey.pynput_backend import PynputHotkey

        return PynputHotkey(on_trigger, paste_keys)
    raise SystemExit(f"paste-sloth: unsupported platform {sys.platform}")
