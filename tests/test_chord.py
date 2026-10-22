"""Chord rules: hold Ctrl, tap Space, tap V before Space comes back up."""

from paste_sloth.hotkey.chord import Action, ChordMachine, KeyEvent
from paste_sloth.hotkey.pastekeys import parse_paste_keys


def press(key, **kwargs):
    return KeyEvent(key, True, **kwargs)


def release(key, **kwargs):
    return KeyEvent(key, False, **kwargs)


def actions(events):
    machine = ChordMachine()
    return [machine.feed(event) for event in events]


def test_trigger_swallows_v_and_the_held_space():
    assert actions(
        [
            press("ctrl"),
            press("space"),
            press("v"),
            release("v"),
            release("space"),
            release("ctrl"),
        ]
    ) == [
        Action.FORWARD,
        Action.SWALLOW,
        Action.TRIGGER,
        Action.SWALLOW,
        Action.SWALLOW,
        Action.FORWARD,
    ]


def test_space_repeats_are_held_back_until_the_chord_ends():
    assert actions([press("ctrl"), press("space"), press("space", repeat=True), release("space")]) == [
        Action.FORWARD,
        Action.SWALLOW,
        Action.SWALLOW,
        Action.REPLAY_SPACE,
    ]


def test_releasing_space_replays_it_so_autocomplete_still_works():
    assert actions([press("ctrl"), press("space"), release("space")])[-1] is Action.REPLAY_SPACE


def test_another_key_cancels_the_chord_and_replays_space():
    assert actions([press("ctrl"), press("space"), press("other"), release("space")]) == [
        Action.FORWARD,
        Action.SWALLOW,
        Action.REPLAY_SPACE,
        Action.FORWARD,
    ]


def test_a_repeated_other_key_does_not_cancel_the_chord():
    assert actions([press("ctrl"), press("space"), press("other", repeat=True), press("v")])[-2:] == [
        Action.FORWARD,
        Action.TRIGGER,
    ]


def test_releasing_ctrl_before_v_replays_space():
    assert actions([press("ctrl"), press("space"), release("ctrl")])[-1] is Action.REPLAY_SPACE


def test_space_before_ctrl_is_not_the_chord():
    assert actions([press("space"), press("ctrl"), press("v")]) == [
        Action.FORWARD,
        Action.FORWARD,
        Action.FORWARD,
    ]


def test_right_ctrl_still_counts_while_left_ctrl_is_held():
    machine = ChordMachine()
    assert machine.feed(press("ctrl")) is Action.FORWARD
    assert machine.feed(press("ctrl")) is Action.FORWARD
    assert machine.feed(release("ctrl")) is Action.FORWARD
    assert machine.ctrl_down
    assert machine.feed(press("space")) is Action.SWALLOW


def test_ctrl_space_esc_is_the_panic_switch():
    assert actions([press("ctrl"), press("space"), press("esc")])[-1] is Action.PANIC


def test_panic_also_works_when_space_was_pressed_before_ctrl():
    assert actions([press("space"), press("ctrl"), press("esc")])[-1] is Action.PANIC


def test_esc_alone_is_forwarded():
    assert actions([press("esc")]) == [Action.FORWARD]


def test_injected_events_do_not_change_the_chord():
    machine = ChordMachine()
    machine.feed(press("ctrl"))
    machine.feed(press("space"))
    assert machine.feed(press("v", injected=True)) is Action.IGNORE
    assert machine.holding_space
    assert machine.feed(press("v")) is Action.TRIGGER


def test_v_repeat_after_the_trigger_is_swallowed():
    assert actions([press("ctrl"), press("space"), press("v"), press("v", repeat=True), release("v")])[-2:] == [
        Action.SWALLOW,
        Action.SWALLOW,
    ]


def test_paste_keys_accepts_aliases_and_rejects_junk():
    assert parse_paste_keys("Ctrl+Shift+V") == ["ctrl", "shift", "v"]
    assert parse_paste_keys("shift+insert") == ["shift", "insert"]
    try:
        parse_paste_keys("ctrl")
    except ValueError:
        return
    raise AssertionError("expected ValueError")
