"""Load ~/.config/paste-sloth/config.toml, then let environment variables override it."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_config_dir

DEFAULTS = {
    "base_url": "http://localhost:11434/v1",
    "api_key": "anything",
    "model": "your-model",
    "style": "markdown",
    "timeout_s": 15.0,
    "max_chars": 20000,
    "paste_keys": "ctrl+v",
}

_ENV = {
    "base_url": "PASTE_SLOTH_BASE_URL",
    "api_key": "PASTE_SLOTH_API_KEY",
    "model": "PASTE_SLOTH_MODEL",
    "style": "PASTE_SLOTH_STYLE",
    "timeout_s": "PASTE_SLOTH_TIMEOUT_S",
    "max_chars": "PASTE_SLOTH_MAX_CHARS",
    "paste_keys": "PASTE_SLOTH_PASTE_KEYS",
}

_FALLBACK_ENV = {
    "base_url": "OPENAI_BASE_URL",
    "api_key": "OPENAI_API_KEY",
}


def config_path() -> Path:
    return Path(user_config_dir("paste-sloth", appauthor=False)) / "config.toml"


def toml_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def write_endpoint(base_url: str, api_key: str, model: str, path: Path | None = None) -> Path:
    """Point paste-sloth at an endpoint, keeping style and paste settings already on disk."""
    destination = path if path is not None else config_path()
    existing: dict = {}
    if destination.is_file():
        with destination.open("rb") as handle:
            loaded = tomllib.load(handle)
        if isinstance(loaded, dict):
            existing = loaded
    style = existing.get("style", DEFAULTS["style"])
    timeout_s = existing.get("timeout_s", DEFAULTS["timeout_s"])
    max_chars = existing.get("max_chars", DEFAULTS["max_chars"])
    paste_keys = existing.get("paste_keys", DEFAULTS["paste_keys"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        "\n".join(
            [
                "# Written by install.py. Text you restructure is sent to this address.",
                f"base_url = {toml_string(base_url)}",
                f"api_key = {toml_string(api_key)}",
                f"model = {toml_string(model)}",
                f"style = {toml_string(str(style))}",
                f"timeout_s = {timeout_s}",
                f"max_chars = {int(max_chars)}",
                f"paste_keys = {toml_string(str(paste_keys))}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return destination


def default_config_text() -> str:
    return """\
# Any OpenAI-compatible server. Ollama, llama.cpp, LM Studio, vLLM, and
# hosted APIs all work. Text you restructure is sent to this address.
base_url = "http://localhost:11434/v1"
api_key = "anything"
model = "your-model"

# "markdown", "csv", "plain", or whatever you want tables to become.
style = "markdown"

timeout_s = 15
max_chars = 20000

# Keys paste-sloth presses after the model replies.
# Linux terminals usually want "ctrl+shift+v". "shift+insert" also copies
# into the primary selection, which some terminals paste from.
paste_keys = "ctrl+v"
"""


@dataclass(frozen=True)
class Config:
    base_url: str
    api_key: str
    model: str
    style: str
    timeout_s: float
    max_chars: int
    paste_keys: str

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        file_values: dict = {}
        source = path if path is not None else config_path()
        if source.is_file():
            with source.open("rb") as handle:
                loaded = tomllib.load(handle)
            if not isinstance(loaded, dict):
                raise SystemExit(f"paste-sloth: {source} must be a TOML table")
            file_values = loaded

        values: dict = {}
        for key, default in DEFAULTS.items():
            env_name = _ENV[key]
            if os.environ.get(env_name):
                raw = os.environ[env_name]
            elif key in file_values and file_values[key] not in (None, ""):
                raw = file_values[key]
            elif _FALLBACK_ENV.get(key) and os.environ.get(_FALLBACK_ENV[key]):
                raw = os.environ[_FALLBACK_ENV[key]]
            else:
                raw = default
            values[key] = _coerce(key, raw)
        return cls(**values)


def _coerce(key: str, raw: object) -> str | float | int:
    if key == "timeout_s":
        return float(raw)
    if key == "max_chars":
        return int(raw)
    return str(raw).strip()
