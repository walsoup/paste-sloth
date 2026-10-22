"""Windows and macOS listener.

Ctrl+Space+V cannot be registered with the normal hotkey APIs, because Space is
not a modifier. pynput sees the raw keys. ``win32_event_filter`` calls
``suppress_event()`` for keys the chord holds back, and ``darwin_intercept``
returns ``None`` to do the same. This backend is untested on those systems.
"""

from __future__ import annotations

import os
import signal
import sys
import threading
import time
from typing import Callable

from paste_sloth.hotkey.chord import Action, ChordMachine, KeyEvent
from paste_sloth.hotkey.pastekeys import parse_paste_keys

# Low-level Windows hook messages and virtual-key codes.
_WM_KEYDOWN = 0x0100
_WM_KEYUP = 0x0101
_WM_SYSKEYDOWN = 0x0104
_WM_SYSKEYUP = 0x0105
_LLKHF_INJECTED = 0x10
_LLKHF_LOWER_IL_INJECTED = 0x02
_WIN_KEYS = {
    0x11: "ctrl",
    0xA2: "ctrl",
    0xA3: "ctrl",
    0x10: "shift",
    0xA0: "shift",
    0xA1: "shift",
    0x12: "alt",
    0xA4: "alt",
    0xA5: "alt",
    0x5B: "cmd",
    0x5C: "cmd",
    0x20: "space",
    0x56: "v",
    0x1B: "esc",
    0x2D: "insert",
}

# macOS virtual keycodes (ANSI).
_MAC_KEYS = {
    59: "ctrl",
    62: "ctrl",
    56: "shift",
    60: "shift",
    58: "alt",
    61: "alt",
    55: "cmd",
    54: "cmd",
    49: "space",
    9: "v",
    53: "esc",
    114: "insert",  # Help/Insert on an extended keyboard
}


class PynputHotkey:
    def __init__(self, on_trigger: Callable[[], None], paste_keys: str) -> None:
        self._on_trigger = on_trigger
        combo = parse_paste_keys(paste_keys)
        # The chord is always Ctrl+Space+V. The paste shortcut follows the platform.
        if sys.platform == "darwin":
            combo = ["cmd" if part == "ctrl" else part for part in combo]
        self._combo = combo
        self._chord = ChordMachine()
        self._lock = threading.RLock()
        self._counts: dict[str, int] = {}
        self._identity_down: set[int] = set()
        self._expect: list[tuple[str, bool]] = []
        self._listener = None
        self._controller = None
        self._keyboard = None

    def run(self) -> None:
        from pynput import keyboard

        self._keyboard = keyboard
        self._controller = keyboard.Controller()
        kwargs = {}
        if sys.platform == "win32":
            kwargs["win32_event_filter"] = self._win32_filter
        elif sys.platform == "darwin":
            kwargs["darwin_intercept"] = self._darwin_intercept
        else:
            raise SystemExit("paste-sloth: the pynput backend is for Windows and macOS")
        self._listener = keyboard.Listener(**kwargs)
        signal.signal(signal.SIGINT, lambda *_args: self.stop())
        signal.signal(signal.SIGTERM, lambda *_args: self.stop())
        self._listener.start()
        print("paste-sloth: listening for Ctrl+Space+V. Ctrl+Space+Esc exits.", flush=True)
        self._listener.join()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()

    def paste(self) -> None:
        modifiers, key = self._combo[:-1], self._combo[-1]
        with self._lock:
            if self._controller is None:
                raise RuntimeError("keyboard listener is not running")
            for name in modifiers:
                if self._counts.get(name, 0) <= 0:
                    self._inject(name, True)
            self._inject(key, True)
            time.sleep(0.01)
            self._inject(key, False)
            for name in reversed(modifiers):
                if self._counts.get(name, 0) <= 0:
                    self._inject(name, False)

    def _win32_filter(self, msg, data):
        down = msg in (_WM_KEYDOWN, _WM_SYSKEYDOWN)
        up = msg in (_WM_KEYUP, _WM_SYSKEYUP)
        if not down and not up:
            return
        injected = bool(getattr(data, "flags", 0) & (_LLKHF_INJECTED | _LLKHF_LOWER_IL_INJECTED))
        name = _WIN_KEYS.get(int(data.vkCode), "other")
        self._handle(int(data.vkCode), name, down=down, injected=injected, mac_event=None)

    def _darwin_intercept(self, event_type, event):
        import Quartz

        key_down = int(getattr(Quartz, "kCGEventKeyDown", 10))
        key_up = int(getattr(Quartz, "kCGEventKeyUp", 11))
        flags_changed = int(getattr(Quartz, "kCGEventFlagsChanged", 12))
        if event_type not in (key_down, key_up, flags_changed):
            return event
        keycode = int(Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode))
        source_pid = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGEventSourceUnixProcessID)
        injected = int(source_pid) == os.getpid()
        if event_type == flags_changed:
            # Modifier keys arrive as a flag change. A press is the transition into the mask.
            mask = _mac_modifier_mask(Quartz, keycode)
            if mask is None:
                return event
            now = bool(Quartz.CGEventGetFlags(event) & mask)
            name = _MAC_KEYS.get(keycode, "other")
            swallow = self._handle(keycode, name, down=now, injected=injected, mac_event=event)
            return None if swallow else event
        name = _MAC_KEYS.get(keycode, "other")
        swallow = self._handle(keycode, name, down=event_type == key_down, injected=injected, mac_event=event)
        return None if swallow else event

    def _handle(self, identity: int, name: str, *, down: bool, injected: bool, mac_event) -> bool:
        """Return True when the current event must not reach other applications."""
        with self._lock:
            echo = self._pop_echo(name, down)
            if injected or echo:
                self._chord.feed(KeyEvent(name, down, injected=True))
                return False
            repeat = down and identity in self._identity_down
            if down:
                self._identity_down.add(identity)
            else:
                self._identity_down.discard(identity)
            if not repeat and name != "other":
                if down:
                    self._counts[name] = self._counts.get(name, 0) + 1
                else:
                    self._counts[name] = max(0, self._counts.get(name, 0) - 1)
            action = self._chord.feed(KeyEvent(name, down, repeat=repeat))
            if action is Action.REPLAY_SPACE:
                # Inject the replacement before suppressing. On Windows,
                # suppress_event() raises and never returns.
                self._inject("space", True)
                self._inject(name, down, identity=identity)
                self._suppress_current()
                return True
            if action is Action.PANIC:
                print("paste-sloth: Ctrl+Space+Esc caught, releasing the keyboard.", file=sys.stderr)
                self.stop()
                try:
                    self._suppress_current()
                finally:
                    os._exit(0)
            trigger = action is Action.TRIGGER
            swallow = action in (Action.SWALLOW, Action.TRIGGER)
        if trigger:
            self._on_trigger()
        if swallow:
            self._suppress_current()
        return swallow

    def _suppress_current(self) -> None:
        if sys.platform == "win32" and self._listener is not None:
            self._listener.suppress_event()

    def _pop_echo(self, name: str, down: bool) -> bool:
        if self._expect and self._expect[0] == (name, down):
            self._expect.pop(0)
            return True
        return False

    def _inject(self, name: str, down: bool, identity: int | None = None) -> None:
        self._expect.append((name, down))
        key = self._key(name, identity)
        if down:
            self._controller.press(key)
        else:
            self._controller.release(key)

    def _key(self, name: str, identity: int | None):
        keyboard = self._keyboard
        special = {
            "ctrl": keyboard.Key.ctrl,
            "shift": keyboard.Key.shift,
            "alt": keyboard.Key.alt,
            "cmd": keyboard.Key.cmd,
            "space": keyboard.Key.space,
            "esc": keyboard.Key.esc,
        }
        if name == "insert":
            return getattr(keyboard.Key, "insert")
        if name in special:
            return special[name]
        if identity is not None:
            return keyboard.KeyCode.from_vk(identity)
        return keyboard.KeyCode.from_char(name)


def _mac_modifier_mask(quartz, keycode: int):
    masks = {
        59: "kCGEventFlagMaskControl",
        62: "kCGEventFlagMaskControl",
        56: "kCGEventFlagMaskShift",
        60: "kCGEventFlagMaskShift",
        58: "kCGEventFlagMaskAlternate",
        61: "kCGEventFlagMaskAlternate",
        55: "kCGEventFlagMaskCommand",
        54: "kCGEventFlagMaskCommand",
    }
    attribute = masks.get(keycode)
    if attribute is None:
        return None
    return getattr(quartz, attribute, None)
