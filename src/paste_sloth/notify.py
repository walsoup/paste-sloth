"""Error notifications. desktop-notifier first, then notify-send, then stderr."""

from __future__ import annotations

import shutil
import subprocess
import sys

_notifier = None


def notify(message: str) -> None:
    if _desktop(message):
        return
    if sys.platform == "linux" and shutil.which("notify-send"):
        subprocess.run(
            ["notify-send", "--app-name=paste-sloth", "paste-sloth", message],
            check=False,
        )
        return
    print(f"paste-sloth: {message}", file=sys.stderr)


def _desktop(message: str) -> bool:
    global _notifier
    try:
        import asyncio

        from desktop_notifier import DesktopNotifier

        if _notifier is None:
            _notifier = DesktopNotifier(app_name="paste-sloth")
        asyncio.run(_notifier.send(title="paste-sloth", message=message))
        return True
    except Exception:
        return False
