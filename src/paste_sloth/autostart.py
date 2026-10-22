"""Write the config file and an autostart entry for this operating system."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from paste_sloth.config import config_path, default_config_text
from paste_sloth.permissions import linux_setup_message, uinput_writable


def install(*, write_config: bool = True) -> int:
    if write_config:
        path = config_path()
        if path.is_file():
            print(f"Config already exists: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(default_config_text(), encoding="utf-8")
            print(f"Wrote {path}")
            print("Run python install.py to choose an endpoint, or edit that file.")

    command = [sys.executable, "-m", "paste_sloth", "run"]
    if sys.platform == "linux":
        _linux_autostart(command)
        print()
        if uinput_writable():
            print("Keyboard access looks ready. Log in again if you only just joined the input group.")
        else:
            print(linux_setup_message())
    elif sys.platform == "win32":
        _windows_autostart(command)
    elif sys.platform == "darwin":
        _macos_autostart(command)
    else:
        print(f"No autostart entry for {sys.platform}. Start it with: paste-sloth run")
    return 0


def _linux_autostart(command: list[str]) -> None:
    directory = Path.home() / ".config" / "autostart"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "paste-sloth.desktop"
    exec_line = " ".join(_desktop_quote(part) for part in command)
    destination.write_text(
        "\n".join(
            [
                "[Desktop Entry]",
                "Type=Application",
                "Version=1.0",
                "Name=paste-sloth",
                "Comment=Restructure the clipboard with Ctrl+Space+V",
                f"Exec={exec_line}",
                "X-GNOME-Autostart-enabled=true",
                "Terminal=false",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"Wrote {destination}")
    print("GNOME starts it on the next login. Until then, run: paste-sloth run")


def _windows_autostart(command: list[str]) -> None:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        print("APPDATA is not set, so no Startup entry was written.")
        return
    directory = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "paste-sloth.cmd"
    quoted = " ".join(f'"{part}"' for part in command)
    destination.write_text(f"@echo off\r\nstart \"\" {quoted}\r\n", encoding="utf-8")
    print(f"Wrote {destination}")


def _macos_autostart(command: list[str]) -> None:
    directory = Path.home() / "Library" / "LaunchAgents"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "com.paste-sloth.plist"
    args = "\n".join(f"    <string>{_xml_escape(part)}</string>" for part in command)
    destination.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.paste-sloth</string>
  <key>ProgramArguments</key>
  <array>
{args}
  </array>
  <key>RunAtLoad</key>
  <true/>
</dict>
</plist>
""",
        encoding="utf-8",
    )
    print(f"Wrote {destination}")
    print("Load it with: launchctl bootstrap gui/$UID ~/Library/LaunchAgents/com.paste-sloth.plist")
    print("Ctrl+Space may already switch input sources on macOS. This backend is untested there.")


def _desktop_quote(part: str) -> str:
    if any(character in part for character in ' \t"\\'):
        escaped = part.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return part


def _xml_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
