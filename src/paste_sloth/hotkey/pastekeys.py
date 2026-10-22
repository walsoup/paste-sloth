"""Parse the `paste_keys` config value, such as ``ctrl+v``."""

from __future__ import annotations

_ALIASES = {
    "control": "ctrl",
    "super": "cmd",
    "meta": "cmd",
    "win": "cmd",
    "command": "cmd",
}
_MODIFIERS = {"ctrl", "shift", "alt", "cmd"}
_KEYS = _MODIFIERS | {"v", "insert"}


def parse_paste_keys(spec: str) -> list[str]:
    parts = [_ALIASES.get(part, part) for part in (p.strip().lower() for p in spec.split("+"))]
    parts = [part for part in parts if part]
    if len(parts) < 2 or any(part not in _KEYS for part in parts):
        raise ValueError(f"paste_keys must look like ctrl+v or ctrl+shift+v, not {spec!r}")
    if parts[-1] in _MODIFIERS:
        raise ValueError(f"paste_keys must end with v or insert, not {spec!r}")
    return parts
