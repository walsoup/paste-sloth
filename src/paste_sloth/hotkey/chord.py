"""Ctrl+Space+V detection that does not depend on the operating system.

The listener forwards every key it does not explicitly hold back, so a normal
Ctrl+Space (autocomplete, input-method switching) still happens: it is delivered
when Space is released, or as soon as another key shows this is not the chord.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(Enum):
    IGNORE = "ignore"
    FORWARD = "forward"
    SWALLOW = "swallow"
    # Emit the Space that was held back, then forward the event that cancelled the chord.
    REPLAY_SPACE = "replay_space"
    # Swallow this V press. The listener runs the cleaner and later swallows V's release
    # and the held Space.
    TRIGGER = "trigger"
    PANIC = "panic"


@dataclass(frozen=True)
class KeyEvent:
    key: str
    down: bool
    repeat: bool = False
    injected: bool = False


class ChordMachine:
    def __init__(self) -> None:
        self._ctrl = 0
        self.space_down = False
        self.holding_space = False
        self._suppress_space_until_up = False
        self._suppress_v_until_up = False

    @property
    def ctrl_down(self) -> bool:
        return self._ctrl > 0

    def feed(self, event: KeyEvent) -> Action:
        if event.injected:
            return Action.IGNORE
        if event.key == "ctrl":
            return self._on_ctrl(event)
        if event.key == "space":
            return self._on_space(event)
        if event.key == "v":
            return self._on_v(event)
        if event.key == "esc" and event.down and not event.repeat and self.ctrl_down and self.space_down:
            return Action.PANIC
        if event.down and not event.repeat and self.holding_space:
            self.holding_space = False
            return Action.REPLAY_SPACE
        return Action.FORWARD

    def _on_ctrl(self, event: KeyEvent) -> Action:
        if not event.repeat:
            if event.down:
                self._ctrl += 1
            else:
                self._ctrl = max(0, self._ctrl - 1)
            if not event.down and not self.ctrl_down and self.holding_space:
                self.holding_space = False
                return Action.REPLAY_SPACE
        return Action.FORWARD

    def _on_space(self, event: KeyEvent) -> Action:
        if event.repeat:
            if self.holding_space or self._suppress_space_until_up:
                return Action.SWALLOW
            return Action.FORWARD
        if event.down:
            self.space_down = True
            if self._suppress_space_until_up:
                self._suppress_space_until_up = False
            if self.ctrl_down:
                self.holding_space = True
                return Action.SWALLOW
            return Action.FORWARD
        self.space_down = False
        if self._suppress_space_until_up:
            self._suppress_space_until_up = False
            return Action.SWALLOW
        if self.holding_space:
            self.holding_space = False
            return Action.REPLAY_SPACE
        return Action.FORWARD

    def _on_v(self, event: KeyEvent) -> Action:
        if self._suppress_v_until_up:
            if event.down and not event.repeat:
                self._suppress_v_until_up = False
            else:
                if not event.down:
                    self._suppress_v_until_up = False
                return Action.SWALLOW
        if event.repeat:
            return Action.FORWARD
        if event.down and self.holding_space and self.ctrl_down:
            self.holding_space = False
            self._suppress_space_until_up = True
            self._suppress_v_until_up = True
            return Action.TRIGGER
        return Action.FORWARD
