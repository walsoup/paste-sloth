"""Command line: run, clean, setup."""

from __future__ import annotations

import argparse
import sys

from paste_sloth import __version__
from paste_sloth.autostart import install
from paste_sloth.cleaner import CleanError, Cleaner
from paste_sloth.clipboard import read_clipboard, write_clipboard
from paste_sloth.config import Config
from paste_sloth.hotkey.pastekeys import parse_paste_keys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="paste-sloth",
        description="Copy as usual. Press Ctrl+Space+V to restructure the clipboard and paste it.",
    )
    parser.add_argument("--version", action="version", version=f"paste-sloth {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="listen for Ctrl+Space+V")
    sub.add_parser("clean", help="restructure the clipboard once and print it")
    sub.add_parser("setup", help="write the config file and an autostart entry")
    args = parser.parse_args(argv)

    if args.command == "setup":
        return install()
    try:
        config = Config.load()
        parse_paste_keys(config.paste_keys)
    except (OSError, ValueError, SystemExit) as exc:
        if isinstance(exc, SystemExit):
            raise
        print(f"paste-sloth: {exc}", file=sys.stderr)
        return 1
    if args.command == "clean":
        return _clean(config)
    from paste_sloth.app import App

    App(config).run()
    return 0


def _clean(config: Config) -> int:
    text = read_clipboard()
    if not text.strip():
        print("Clipboard is empty.", file=sys.stderr)
        return 1
    if len(text) > config.max_chars:
        print(
            f"Clipboard is {len(text)} characters, over the limit of {config.max_chars}.",
            file=sys.stderr,
        )
        return 1
    try:
        result = Cleaner(config).clean(text)
    except CleanError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    write_clipboard(result, primary="insert" in parse_paste_keys(config.paste_keys))
    sys.stdout.write(result)
    if not result.endswith("\n"):
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
