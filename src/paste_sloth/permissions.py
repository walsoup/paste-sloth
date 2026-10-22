"""One-time Linux access to keyboards and the virtual keyboard device."""

from __future__ import annotations

import os

LINUX_SETUP_STEPS = """\
sudo usermod -aG input "$USER"
echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/99-paste-sloth.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
"""

# Membership in `input` lets this user's processes read every keystroke.
# Any tool that remaps keys on Wayland needs the same access. The grab is
# released automatically if paste-sloth exits or crashes.


def uinput_writable() -> bool:
    return os.access("/dev/uinput", os.W_OK)


def linux_setup_message() -> str:
    return (
        "paste-sloth cannot read keyboards or create a virtual one yet.\n"
        "Run these once, then log out and back in so the new group applies:\n\n"
        f"{LINUX_SETUP_STEPS}\n"
        "The input group can see every keystroke. That is what a Wayland\n"
        "key remapper needs in order to catch Ctrl+Space+V in any app."
    )
