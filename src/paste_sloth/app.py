"""Trigger handling: one clean at a time, then paste. Failures leave the clipboard alone."""

from __future__ import annotations

import threading
import time

from paste_sloth.cleaner import CleanError, Cleaner
from paste_sloth.clipboard import read_clipboard, write_clipboard
from paste_sloth.config import Config
from paste_sloth.hotkey import create_hotkey
from paste_sloth.hotkey.pastekeys import parse_paste_keys
from paste_sloth.notify import notify


class App:
    def __init__(
        self,
        config: Config,
        cleaner=None,
        clipboard=None,
        notify=notify,
        hotkey=None,
        paste_delay: float = 0.05,
    ) -> None:
        self._config = config
        self._cleaner = cleaner or Cleaner(config)
        self._clipboard = clipboard or _Clipboard()
        self._notify = notify
        self._paste_delay = paste_delay
        self._busy = threading.Lock()
        self._hotkey = hotkey if hotkey is not None else create_hotkey(self.on_trigger, config.paste_keys)
        self._sets_primary = "insert" in parse_paste_keys(config.paste_keys)

    def run(self) -> None:
        print(
            f"paste-sloth: model {self._config.model} at {self._config.base_url}",
            flush=True,
        )
        self._hotkey.run()

    def on_trigger(self) -> bool:
        if not self._busy.acquire(blocking=False):
            return False
        threading.Thread(target=self._worker, name="paste-sloth", daemon=True).start()
        return True

    def _worker(self) -> None:
        try:
            self._job()
        finally:
            self._busy.release()

    def _job(self) -> None:
        try:
            text = self._clipboard.read()
            if not text or not text.strip():
                self._notify("Clipboard is empty.")
                return
            if len(text) > self._config.max_chars:
                self._notify(f"Clipboard is {len(text)} characters, over the limit of {self._config.max_chars}.")
                return
            self._notify("Restructuring clipboard…")
            result = self._cleaner.clean(text)
            self._clipboard.write(result, primary=self._sets_primary)
            time.sleep(self._paste_delay)
            self._hotkey.paste()
        except CleanError as exc:
            self._notify(str(exc))
        except Exception as exc:
            self._notify(f"paste-sloth failed: {exc}")


class _Clipboard:
    def read(self) -> str:
        return read_clipboard()

    def write(self, text: str, *, primary: bool) -> None:
        write_clipboard(text, primary=primary)
