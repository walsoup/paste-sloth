"""Sanitizer, number check, and the one retry."""

from paste_sloth.cleaner import CleanError, Cleaner, introduces_numbers, max_tokens_for, sanitize
from paste_sloth.config import Config


class ScriptedClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, *, system, user, max_tokens):
        self.calls.append({"system": system, "user": user, "max_tokens": max_tokens})
        if not self.replies:
            raise RuntimeError("no scripted reply left")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def cleaner(replies, style="markdown"):
    config = Config(
        base_url="http://127.0.0.1:9/v1",
        api_key="test",
        model="test",
        style=style,
        timeout_s=15,
        max_chars=20000,
        paste_keys="ctrl+v",
    )
    client = ScriptedClient(replies)
    return Cleaner(config, client), client


def test_sanitize_strips_a_wrapping_fence_and_a_lead_in():
    raw = "Here is the table:\n\n```markdown\n| a | b |\n| --- | --- |\n| 1 | 2 |\n```\nLet me know if you need anything else."
    assert sanitize(raw) == "| a | b |\n| --- | --- |\n| 1 | 2 |"


def test_sanitize_leaves_a_fence_that_is_only_part_of_the_text():
    raw = "keep this\n```\ncode\n```"
    assert sanitize(raw) == raw


def test_invented_numbers_are_rejected_and_dropped_numbers_are_kept():
    assert introduces_numbers("total 10", "total 11")
    assert not introduces_numbers("2024-10-22 error", "error")
    assert not introduces_numbers("10 and 10", "10")


def test_list_markers_the_model_adds_are_not_treated_as_data():
    source = "apples\nbananas"
    output = "1. apples\n2. bananas"
    assert not introduces_numbers(source, output)
    assert introduces_numbers(source, "1. apples cost 4")


def test_decimal_and_thousands_tokens_have_to_match_exactly():
    assert not introduces_numbers("price 1,200", "price 1,200")
    assert introduces_numbers("price 1,200", "price 1200")
    assert introduces_numbers("pi is 3.14", "pi is 3.140")


def test_clean_retries_once_when_the_first_reply_invents_a_number():
    made, client = cleaner(["The total is 99.", "alpha, beta"])
    assert made.clean("alpha, beta") == "alpha, beta"
    assert len(client.calls) == 2
    assert "added or changed numbers" in client.calls[1]["user"]
    assert "markdown" in client.calls[0]["system"]
    assert client.calls[0]["max_tokens"] == max_tokens_for("alpha, beta")


def test_clean_gives_up_after_the_second_invented_number():
    made, client = cleaner(["value 5", "value 6"])
    try:
        made.clean("no digits here")
    except CleanError as exc:
        assert "numbers" in str(exc)
    else:
        raise AssertionError("expected CleanError")
    assert len(client.calls) == 2


def test_clean_retries_an_empty_reply_once():
    made, _client = cleaner(["  ```\n\n```  ", "kept"])
    assert made.clean("kept") == "kept"


def test_api_errors_are_reported_without_a_second_attempt():
    made, client = cleaner([RuntimeError("connection refused")])
    try:
        made.clean("hello")
    except CleanError as exc:
        assert "connection refused" in str(exc)
        assert "127.0.0.1" in str(exc)
    else:
        raise AssertionError("expected CleanError")
    assert len(client.calls) == 1


def test_style_is_inserted_without_interpreting_braces():
    made, client = cleaner(["same"], style="a {table}")
    assert made.clean("same") == "same"
    assert "a {table}" in client.calls[0]["system"]
