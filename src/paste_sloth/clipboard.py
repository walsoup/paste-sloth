"""Read and write the clipboard. Wayland uses wl-copy; other systems use pyperclip."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time


def _wayland() -> bool:
    if sys.platform != "linux":
        return False
    from os import environ

    return bool(environ.get("WAYLAND_DISPLAY")) and shutil.which("wl-copy") and shutil.which("wl-paste")


def read_clipboard() -> str:
    if _wayland():
        return _wl_paste()
    if shutil.which("xclip"):
        return _xclip_read()
    import pyperclip

    return pyperclip.paste() or ""


def write_clipboard(text: str, *, primary: bool = False) -> None:
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            _write_once(text, primary=primary)
            return
        except Exception as exc:
            last_error = exc
            time.sleep(0.05 * (attempt + 1))
    raise RuntimeError(f"Could not write the clipboard: {last_error}")


def _write_once(text: str, *, primary: bool) -> None:
    if _wayland():
        _wl_copy(text, primary=False)
        if primary:
            _wl_copy(text, primary=True)
        return
    if shutil.which("xclip"):
        _xclip_write(text, selection="clipboard")
        if primary:
            _xclip_write(text, selection="primary")
        return
    import pyperclip

    pyperclip.copy(text)


def _wl_copy(text: str, *, primary: bool) -> None:
    command = ["wl-copy", "--type", "text/plain"]
    if primary:
        command.append("--primary")
    # wl-copy forks a process that keeps the clipboard alive. That fork must
    # not inherit our stdout pipe, or a caller waiting on this process never
    # sees EOF.
    result = subprocess.run(
        command,
        input=text.encode(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"wl-copy exited {result.returncode}")


def _wl_paste() -> str:
    result = subprocess.run(["wl-paste", "--no-newline"], capture_output=True, check=False)
    if result.returncode != 0:
        return ""
    return result.stdout.decode(errors="replace")


def _xclip_write(text: str, *, selection: str) -> None:
    result = subprocess.run(
        ["xclip", "-selection", selection, "-t", "text/plain"],
        input=text.encode(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"xclip exited {result.returncode}")


def _xclip_read() -> str:
    result = subprocess.run(
        ["xclip", "-selection", "clipboard", "-o"],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.decode(errors="replace")
