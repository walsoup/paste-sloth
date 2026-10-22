"""The trigger does one clean at a time and does not paste when cleaning fails."""

import threading

from paste_sloth.app import App
from paste_sloth.cleaner import CleanError
from paste_sloth.config import Config


class Clip:
    def __init__(self, text):
        self.text = text
        self.writes = []

    def read(self):
        return self.text

    def write(self, text, *, primary):
        self.writes.append((text, primary))


class Keys:
    def __init__(self):
        self.pastes = 0

    def paste(self):
        self.pastes += 1

    def run(self):
        raise AssertionError("run should not be called")

    def stop(self):
        pass


def config(**overrides):
    values = dict(
        base_url="http://127.0.0.1:9/v1",
        api_key="test",
        model="test",
        style="markdown",
        timeout_s=15,
        max_chars=20,
        paste_keys="ctrl+v",
    )
    values.update(overrides)
    return Config(**values)


def test_a_failed_clean_does_not_paste_or_overwrite_the_clipboard():
    notes = []
    clip = Clip("alpha, beta")
    keys = Keys()

    class Boom:
        def clean(self, text):
            raise CleanError("Model added or changed numbers. Clipboard was left unchanged.")

    app = App(config(), cleaner=Boom(), clipboard=clip, notify=notes.append, hotkey=keys, paste_delay=0)
    app._job()
    assert keys.pastes == 0
    assert clip.writes == []
    assert any("numbers" in note for note in notes)


def test_success_writes_the_clipboard_then_pastes():
    clip = Clip("a, b")
    keys = Keys()
    order = []

    class Ok:
        def clean(self, text):
            order.append("clean")
            return "a | b"

    class OrderingKeys(Keys):
        def paste(self):
            order.append(("paste", list(clip.writes)))
            self.pastes += 1

    keys = OrderingKeys()
    app = App(config(), cleaner=Ok(), clipboard=clip, notify=lambda _message: None, hotkey=keys, paste_delay=0)
    app._job()
    assert keys.pastes == 1
    assert clip.writes == [("a | b", False)]
    assert order[0] == "clean"
    assert order[1][0] == "paste"


def test_shift_insert_also_fills_the_primary_selection():
    clip = Clip("a, b")

    class Ok:
        def clean(self, text):
            return "a | b"

    app = App(
        config(paste_keys="shift+insert"),
        cleaner=Ok(),
        clipboard=clip,
        notify=lambda _message: None,
        hotkey=Keys(),
        paste_delay=0,
    )
    app._job()
    assert clip.writes == [("a | b", True)]


def test_oversized_clipboard_is_not_sent():
    sent = []

    class Spy:
        def clean(self, text):
            sent.append(text)
            return text

    notes = []
    app = App(
        config(max_chars=4),
        cleaner=Spy(),
        clipboard=Clip("too long"),
        notify=notes.append,
        hotkey=Keys(),
        paste_delay=0,
    )
    app._job()
    assert sent == []
    assert any("limit" in note for note in notes)


def test_a_second_trigger_is_ignored_while_the_first_is_running():
    started = threading.Event()
    release = threading.Event()

    class Slow:
        def clean(self, text):
            started.set()
            assert release.wait(2)
            return text

    app = App(
        config(),
        cleaner=Slow(),
        clipboard=Clip("text"),
        notify=lambda _message: None,
        hotkey=Keys(),
        paste_delay=0,
    )
    assert app.on_trigger() is True
    assert started.wait(1)
    assert app.on_trigger() is False
    release.set()
    # Let the worker release the lock before the test process exits.
    assert app._busy.acquire(timeout=2)
    app._busy.release()
