#!/usr/bin/env python3
"""Install paste-sloth and choose a model.

Enter uses your own OpenAI-compatible endpoint. Down arrow, then Enter,
installs 1-bit Gemma 4 E2B locally.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _install_package() -> None:
    root = Path(__file__).resolve().parent
    if not (root / "pyproject.toml").is_file():
        return
    print("Installing paste-sloth into this Python...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-e", str(root)],
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit("Could not install paste-sloth into this Python.")


if __name__ == "__main__":
    _install_package()
    src = Path(__file__).resolve().parent / "src"
    if src.is_dir():
        sys.path.insert(0, str(src))
    from paste_sloth.installer import main

    raise SystemExit(main(ensure=False))
