"""Linux listener: exclusive evdev grab, replay through a uinput keyboard.

Wayland does not let an ordinary app watch global keys or type into other
windows. This is the same approach keyd and input-remapper use. The grab is
dropped on the way out, and the kernel drops it if the process crashes, so a
crash does not leave the keyboard dead.

Ctrl+Space+Esc releases the keyboard and exits.
"""

from __future__ import annotations

import os
import select
import signal
import sys
import threading
import time
from typing import Callable

from evdev import InputDevice, UInput, ecodes, list_devices

from paste_sloth.hotkey.chord import Action, ChordMachine, KeyEvent
from paste_sloth.hotkey.pastekeys import parse_paste_keys
from paste_sloth.permissions import linux_setup_message, uinput_writable

_DEVICE_NAME = "paste-sloth"

_CHORD_KEYS = {
    ecodes.KEY_LEFTCTRL: "ctrl",
    ecodes.KEY_RIGHTCTRL: "ctrl",
    ecodes.KEY_SPACE: "space",
    ecodes.KEY_V: "v",
    ecodes.KEY_ESC: "esc",
}

_PASTE_CODE = {
    "ctrl": ecodes.KEY_LEFTCTRL,
    "shift": ecodes.KEY_LEFTSHIFT,
    "alt": ecodes.KEY_LEFTALT,
    "cmd": ecodes.KEY_LEFTMETA,
    "v": ecodes.KEY_V,
    "insert": ecodes.KEY_INSERT,
}

_PHYSICAL = {
    "ctrl": (ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL),
    "shift": (ecodes.KEY_LEFTSHIFT, ecodes.KEY_RIGHTSHIFT),
    "alt": (ecodes.KEY_LEFTALT, ecodes.KEY_RIGHTALT),
    "cmd": (ecodes.KEY_LEFTMETA, ecodes.KEY_RIGHTMETA),
    "v": (ecodes.KEY_V,),
    "insert": (ecodes.KEY_INSERT,),
}


def _open_uinput() -> UInput:
    try:
        return UInput({ecodes.EV_KEY: _keycodes()}, name=_DEVICE_NAME)
    except Exception:
        return UInput({ecodes.EV_KEY: list(range(1, 256))}, name=_DEVICE_NAME)


def _keycodes() -> list[int]:
    codes = {code for code in range(1, 256)}
    for value in ecodes.keys.values():
        if isinstance(value, int) and value > 0:
            codes.add(value)
    return sorted(codes)


class LinuxEvdevHotkey:
    def __init__(self, on_trigger: Callable[[], None], paste_keys: str) -> None:
        self._on_trigger = on_trigger
        self._combo = parse_paste_keys(paste_keys)
        self._chord = ChordMachine()
        self._lock = threading.Lock()
        self._held: set[int] = set()
        self._grabbed: list[InputDevice] = []
        self._ui: UInput | None = None
        self._running = False
        self._wake_r, self._wake_w = os.pipe()
        os.set_blocking(self._wake_r, False)

    def run(self) -> None:
        if not uinput_writable():
            raise SystemExit(linux_setup_message())
        self._running = True
        signal.signal(signal.SIGINT, self._on_signal)
        signal.signal(signal.SIGTERM, self._on_signal)
        try:
            self._ui = _open_uinput()
            self._scan_devices()
            if not self._grabbed:
                raise SystemExit(linux_setup_message())
            print("paste-sloth: listening for Ctrl+Space+V. Ctrl+Space+Esc exits.", flush=True)
            self._loop()
        except SystemExit:
            raise
        except Exception as exc:
            raise SystemExit(f"{linux_setup_message()}\n\n({exc})") from exc
        finally:
            self._release()

    def stop(self) -> None:
        self._running = False
        try:
            os.write(self._wake_w, b"\x00")
        except OSError:
            pass

    def paste(self) -> None:
        modifiers, key = self._combo[:-1], self._combo[-1]
        with self._lock:
            if self._ui is None:
                raise RuntimeError("keyboard listener is not running")
            for name in modifiers:
                if not self._physically_held(name):
                    self._write(self._code(name), 1)
            self._write(self._code(key), 1)
            time.sleep(0.01)
            self._write(self._code(key), 0)
            for name in reversed(modifiers):
                if not self._physically_held(name):
                    self._write(self._code(name), 0)

    def _on_signal(self, _signum, _frame) -> None:
        self.stop()

    def _loop(self) -> None:
        next_scan = time.monotonic() + 2.0
        while self._running:
            devices = list(self._grabbed)
            readable, _, _ = select.select([self._wake_r, *(dev.fd for dev in devices)], [], [], 2.0)
            if not self._running:
                break
            for dev in devices:
                if dev.fd in readable:
                    self._read_device(dev)
            if self._wake_r in readable:
                try:
                    os.read(self._wake_r, 64)
                except OSError:
                    pass
            if time.monotonic() >= next_scan:
                self._scan_devices()
                next_scan = time.monotonic() + 2.0

    def _read_device(self, dev: InputDevice) -> None:
        try:
            events = list(dev.read())
        except (BlockingIOError, OSError):
            self._drop(dev)
            return
        for event in events:
            self._on_event(event)

    def _on_event(self, event) -> None:
        if event.type != ecodes.EV_KEY or event.value not in (0, 1, 2):
            return
        code, value = event.code, event.value
        trigger = False
        panic = False
        with self._lock:
            if value == 0:
                self._held.discard(code)
            else:
                self._held.add(code)
            action = self._chord.feed(
                KeyEvent(
                    key=_CHORD_KEYS.get(code, "other"),
                    down=value != 0,
                    repeat=value == 2,
                )
            )
            if action is Action.FORWARD:
                self._write(code, value)
            elif action is Action.REPLAY_SPACE:
                self._write(ecodes.KEY_SPACE, 1)
                self._write(code, value)
            elif action is Action.TRIGGER:
                trigger = True
            elif action is Action.PANIC:
                panic = True
        if trigger:
            self._on_trigger()
        if panic:
            self._panic()

    def _scan_devices(self) -> None:
        own = self._ui.device.path if self._ui is not None and self._ui.device is not None else None
        known = {dev.path for dev in self._grabbed}
        for path in list_devices():
            if path == own or path in known:
                continue
            try:
                dev = InputDevice(path)
            except OSError:
                continue
            if not _is_keyboard(dev):
                dev.close()
                continue
            try:
                dev.grab()
            except OSError:
                dev.close()
                continue
            os.set_blocking(dev.fd, False)
            self._grabbed.append(dev)

    def _drop(self, dev: InputDevice) -> None:
        if dev in self._grabbed:
            self._grabbed.remove(dev)
        try:
            dev.ungrab()
        except OSError:
            pass
        try:
            dev.close()
        except OSError:
            pass

    def _write(self, code: int, value: int) -> None:
        if self._ui is None:
            return
        self._ui.write(ecodes.EV_KEY, code, value)
        self._ui.syn()

    def _physically_held(self, name: str) -> bool:
        return any(code in self._held for code in _PHYSICAL.get(name, ()))

    def _code(self, name: str) -> int:
        try:
            return _PASTE_CODE[name]
        except KeyError as exc:
            raise RuntimeError(f"cannot emit {name!r}") from exc

    def _panic(self) -> None:
        print("paste-sloth: Ctrl+Space+Esc caught, releasing the keyboard.", file=sys.stderr)
        self._release()
        os._exit(0)

    def _release(self) -> None:
        self._running = False
        for dev in list(self._grabbed):
            self._drop(dev)
        if self._ui is not None:
            try:
                self._ui.close()
            except OSError:
                pass
            self._ui = None


def _is_keyboard(dev: InputDevice) -> bool:
    if dev.name == _DEVICE_NAME:
        return False
    keys = set(dev.capabilities().get(ecodes.EV_KEY, []))
    return ecodes.KEY_SPACE in keys and ecodes.KEY_V in keys and ecodes.KEY_LEFTCTRL in keys
