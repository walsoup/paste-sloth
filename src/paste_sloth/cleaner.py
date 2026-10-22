"""Turn clipboard text into structured text, and refuse invented numbers."""

from __future__ import annotations

import re
from typing import Protocol

SYSTEM_PROMPT = """\
You restructure clipboard text. Reply with ONLY the restructured text: no preamble,
no explanation, no closing remarks, no code fence around the whole reply.
Keep every value from the input. Never invent or change data.
Pick the structure that fits: tables become {style} tables, JSON becomes pretty JSON,
logs become one clean entry per line, hard-wrapped prose becomes joined paragraphs.
If the text is already clean, return it unchanged.\
"""

_FENCE = re.compile(r"^\s*```[^\n]*\n(.*)\n```\s*$", re.DOTALL)
_PREAMBLE = re.compile(
    r"^(?:here(?:'s| is| are)|sure|okay|ok|certainly|of course|"
    r"the (?:restructured|formatted|cleaned|following)|below is|this is the)\b.{0,120}$",
    re.IGNORECASE,
)
_CLOSER = re.compile(
    r"^(?:let me know|hope this helps|happy to|feel free to)\b.{0,120}$",
    re.IGNORECASE,
)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_LIST_MARKER = re.compile(r"(?m)^[ \t]{0,3}\d{1,3}[.)](?=[ \t])")

_RETRY_NUMBERS = (
    "Your previous reply added or changed numbers. Restructure the text again. "
    "Reply with only the restructured text. Do not introduce any number that is not in the input."
)
_RETRY_EMPTY = "Reply with only the restructured text. Your previous reply was empty."


class CleanError(Exception):
    """The clipboard must stay as it was."""


class ChatClient(Protocol):
    def complete(self, *, system: str, user: str, max_tokens: int) -> str: ...


def max_tokens_for(text: str) -> int:
    approximate_input = max(1, len(text) // 4)
    return min(8192, max(256, int(approximate_input * 1.5) + 64))


def sanitize(text: str) -> str:
    """Drop a wrapping code fence and a single lead-in or sign-off line.

    Models put those in either order, so this peels them until the text settles.
    A fence that is only part of the reply is left alone.
    """
    cleaned = text.replace("\r\n", "\n").strip()
    for _ in range(4):
        fenced = _FENCE.match(cleaned)
        if fenced:
            cleaned = fenced.group(1).strip()
            continue
        lines = cleaned.split("\n")
        changed = False
        if len(lines) >= 2 and _PREAMBLE.match(lines[0].strip()):
            lines = lines[1:]
            if lines and not lines[0].strip():
                lines = lines[1:]
            changed = True
        if len(lines) >= 2 and _CLOSER.match(lines[-1].strip()):
            lines = lines[:-1]
            if lines and not lines[-1].strip():
                lines = lines[:-1]
            changed = True
        if not changed:
            break
        cleaned = "\n".join(lines).strip()
    return cleaned


def number_tokens(text: str, *, ignore_list_markers: bool) -> set[str]:
    if ignore_list_markers:
        text = _LIST_MARKER.sub("", text)
    return set(_NUMBER.findall(text))


def introduces_numbers(source: str, output: str) -> bool:
    """True when the output contains a number the input never had.

    Dropped numbers are allowed: stripping timestamps from a log is legitimate.
    Ordered-list markers the model adds (``1.``, ``2)``) are not data.
    """
    invented = number_tokens(output, ignore_list_markers=True) - number_tokens(source, ignore_list_markers=False)
    return bool(invented)


class OpenAIChatClient:
    """One long-lived client so the HTTP connection stays warm."""

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout_s: float) -> None:
        from openai import OpenAI

        self._model = model
        self._client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout_s)

    def complete(self, *, system: str, user: str, max_tokens: int) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            temperature=0,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        content = response.choices[0].message.content if response.choices else None
        return content or ""


class Cleaner:
    def __init__(self, config, client: ChatClient | None = None) -> None:
        self._style = config.style
        self._base_url = config.base_url
        self._client = client or OpenAIChatClient(
            base_url=config.base_url,
            api_key=config.api_key,
            model=config.model,
            timeout_s=config.timeout_s,
        )

    def clean(self, text: str) -> str:
        system = SYSTEM_PROMPT.replace("{style}", self._style)
        extra = ""
        last_error = "Model returned an empty result. Clipboard was left unchanged."
        for _ in range(2):
            user = f"{extra}\n\n{text}" if extra else text
            try:
                raw = self._client.complete(system=system, user=user, max_tokens=max_tokens_for(text))
            except CleanError:
                raise
            except Exception as exc:
                raise CleanError(f"Model request failed ({self._base_url}): {exc}") from exc
            cleaned = sanitize(raw)
            if not cleaned:
                extra = _RETRY_EMPTY
                last_error = "Model returned an empty result. Clipboard was left unchanged."
                continue
            if introduces_numbers(text, cleaned):
                extra = _RETRY_NUMBERS
                last_error = "Model added or changed numbers. Clipboard was left unchanged."
                continue
            return cleaned
        raise CleanError(last_error)
