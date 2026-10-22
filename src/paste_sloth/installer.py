"""Choose a bring-your-own endpoint, or install 1-bit Gemma 4 E2B."""

from __future__ import annotations

import argparse
import json
import shlex
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from paste_sloth.autostart import install as install_autostart
from paste_sloth.config import write_endpoint

# Google publishes no 1-bit Gemma 4. This is an importance-matrix IQ1_S quant
# of their instruction-tuned E2B weights, about 2.4 GB.
GEMMA_REPO = "mradermacher/gemma-4-E2B-it-qat-q4_0-unquantized-i1-GGUF"
GEMMA_QUANT = "IQ1_S"
GEMMA_MODEL = f"hf.co/{GEMMA_REPO}:{GEMMA_QUANT}"
OLLAMA_BASE = "http://127.0.0.1:11434/v1"
OLLAMA_KEY = "ollama"

CHOICES = (
    ("Bring your own endpoint and API key", "byok"),
    ("Install Gemma 4 E2B, 1-bit, on this machine", "gemma"),
)
DETAILS = (
    "Any OpenAI-compatible server. Clipboard text is sent there.",
    "About 2.4 GB, on this machine. Down arrow, then Enter.",
)


def apply_key(index: int, key: str) -> tuple[int, bool]:
    """Move the highlight. Enter and 1/2 choose a row."""
    count = len(CHOICES)
    if key == "down":
        return min(count - 1, index + 1), False
    if key == "up":
        return max(0, index - 1), False
    if key == "1":
        return 0, True
    if key == "2":
        return 1, True
    if key == "enter":
        return index, True
    return index, False


def render_menu(index: int) -> str:
    lines = [
        "paste-sloth",
        "",
        "Copy as usual. Ctrl+Space+V pastes the reformatted text.",
        "",
        "How should it reach a model?",
        "",
    ]
    for row, (label, _choice) in enumerate(CHOICES):
        marker = ">" if row == index else " "
        lines.append(f"  {marker} {label}")
        lines.append(f"      {DETAILS[row]}")
    lines.extend(
        [
            "",
            "up and down to move    enter to choose    q to quit",
            "",
        ]
    )
    return "\n".join(lines)


def present_menu(index: int) -> str:
    """Color the plain menu when a terminal can show it. Line count stays the same."""
    text = render_menu(index)
    if not sys.stdout.isatty():
        return text
    painted: list[str] = []
    for line in text.splitlines():
        if line == "paste-sloth":
            painted.append(f"\033[1m{line}\033[0m")
        elif line.startswith("  >"):
            painted.append(f"\033[1;36m{line}\033[0m")
        elif line.startswith("      "):
            painted.append(f"\033[2m{line}\033[0m")
        else:
            painted.append(line)
    return "\n".join(painted) + "\n"


def ollama_install_command(platform: str) -> list[str] | None:
    if platform == "linux":
        return ["sudo", "sh", "-c", "curl -fsSL https://ollama.com/install.sh | sh"]
    if platform == "darwin":
        return ["brew", "install", "ollama"]
    if platform == "win32":
        return [
            "winget",
            "install",
            "-e",
            "--id",
            "Ollama.Ollama",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ]
    return None


def main(argv: list[str] | None = None, *, setup: bool = True, ensure: bool = True) -> int:
    parser = argparse.ArgumentParser(description="Choose an endpoint, or install 1-bit Gemma 4 E2B.")
    parser.add_argument("--gemma", action="store_true", help="install 1-bit Gemma 4 E2B without the menu")
    parser.add_argument("--byok", action="store_true", help="write an endpoint from the flags below")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--dry-run", action="store_true", help="print the Gemma install steps and do not download")
    args = parser.parse_args(argv)

    if ensure:
        _ensure_package()

    if args.gemma and args.byok:
        print("Pass either --gemma or --byok.", file=sys.stderr)
        return 2
    if args.dry_run:
        _print_gemma_plan()
        return 0
    if args.gemma:
        choice = "gemma"
    elif args.byok:
        choice = "byok"
    elif sys.stdin.isatty() and sys.stdout.isatty():
        choice = _choose()
    else:
        print("Run install.py in a terminal, or pass --gemma or --byok.", file=sys.stderr)
        return 2

    if choice == "gemma":
        install_gemma()
        path = write_endpoint(OLLAMA_BASE, OLLAMA_KEY, GEMMA_MODEL)
    else:
        base_url, api_key, model = _byok_answers(args)
        path = write_endpoint(base_url, api_key, model)
    print(f"Wrote {path}")
    if setup:
        return install_autostart(write_config=False)
    return 0


def install_gemma() -> None:
    print("Gemma 4 E2B at IQ1_S is about 2.4 GB. The embedding table is most of that.")
    binary = _find_ollama()
    if binary is None:
        _install_ollama()
        binary = _find_ollama()
    if binary is None:
        raise SystemExit("Ollama is installed but not on PATH. Open it, then run install.py again.")
    _ensure_server(binary)
    print(f"Downloading {GEMMA_MODEL}")
    subprocess.run([binary, "pull", GEMMA_MODEL], check=True)
    _warm(binary)


def _byok_answers(args) -> tuple[str, str, str]:
    if args.base_url and args.model:
        return args.base_url.strip(), args.api_key.strip() or "anything", args.model.strip()
    if not sys.stdin.isatty():
        raise SystemExit("--byok needs --base-url and --model when stdin is not a terminal.")
    base_url = input("Base URL [https://api.openai.com/v1]: ").strip() or "https://api.openai.com/v1"
    import getpass

    api_key = getpass.getpass("API key (input hidden): ").strip()
    if not api_key and "localhost" not in base_url and "127.0.0.1" not in base_url:
        raise SystemExit("An API key is required for that endpoint.")
    model = input("Model name: ").strip()
    if not model:
        raise SystemExit("A model name is required.")
    return base_url, api_key or "anything", model


def _print_gemma_plan() -> None:
    command = ollama_install_command(sys.platform)
    print("Would install Ollama with:")
    shown = " ".join(shlex.quote(part) for part in command) if command else "(no automatic install for this platform)"
    print("  " + shown)
    print(f"Would run: ollama pull {GEMMA_MODEL}")
    print(f"Would set base_url = {OLLAMA_BASE}")
    print(f"Would set model = {GEMMA_MODEL}")


def _choose() -> str:
    if sys.platform == "win32":
        _enable_windows_vt()
        return _menu_loop(_read_key_windows)
    return _menu_loop_unix()


def _menu_loop(read_key) -> str:
    index = 0
    painted = 0
    while True:
        text = present_menu(index)
        if painted:
            sys.stdout.write(f"\x1b[{painted}A")
        sys.stdout.write(text)
        sys.stdout.flush()
        painted = text.count("\n") or 1
        key = read_key()
        if key == "quit":
            raise SystemExit(0)
        index, chosen = apply_key(index, key)
        if chosen:
            sys.stdout.write("\n")
            return CHOICES[index][1]


def _menu_loop_unix() -> str:
    import termios
    import tty

    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        return _menu_loop(_read_key_unix)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)


def _read_key_unix() -> str:
    character = sys.stdin.read(1)
    if character == "\x1b":
        rest = sys.stdin.read(2)
        return {"[A": "up", "[B": "down"}.get(rest, "")
    if character in ("\r", "\n"):
        return "enter"
    if character in ("\x03", "q", "Q"):
        return "quit"
    if character in "12":
        return character
    if character in ("j", "k"):
        return {"j": "down", "k": "up"}[character]
    return ""


def _read_key_windows() -> str:
    import msvcrt

    character = msvcrt.getwch()
    if character in ("\r", "\n"):
        return "enter"
    if character in ("\x00", "\xe0"):
        arrow = msvcrt.getwch()
        return {"H": "up", "P": "down"}.get(arrow, "")
    if character in ("q", "Q", "\x03"):
        return "quit"
    if character in "12":
        return character
    return ""


def _enable_windows_vt() -> None:
    try:
        import ctypes

        handle = ctypes.windll.kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint()
        ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        ctypes.windll.kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        return


def _ensure_package() -> None:
    root = Path(__file__).resolve().parents[2]
    if not (root / "pyproject.toml").is_file():
        return
    print("Installing paste-sloth into this Python...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-e", str(root)],
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit("Could not install paste-sloth into this Python.")


def _install_ollama() -> None:
    command = ollama_install_command(sys.platform)
    if command is None:
        raise SystemExit("Install Ollama from https://ollama.com/download, open it, then run this again.")
    if command[0] == "brew" and shutil.which("brew") is None:
        raise SystemExit("Homebrew is not installed. Install Ollama from https://ollama.com/download, open it, then run this again.")
    if command[0] == "winget" and shutil.which("winget") is None:
        raise SystemExit("winget is not installed. Install Ollama from https://ollama.com/download, open it, then run this again.")
    if command[0] == "sudo" and shutil.which("curl") is None:
        raise SystemExit("curl is required to install Ollama.")
    print("Installing Ollama. This can ask for your password.")
    subprocess.run(command, check=True)
    if sys.platform == "darwin":
        subprocess.run(["brew", "services", "start", "ollama"], check=False)


def _find_ollama() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    candidates = []
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        candidates.append(Path(local) / "Programs" / "Ollama" / "ollama.exe")
    elif sys.platform == "darwin":
        candidates.extend([Path("/opt/homebrew/bin/ollama"), Path("/usr/local/bin/ollama")])
    else:
        candidates.extend([Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")])
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


def _server_up() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=1) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _ensure_server(binary: str) -> None:
    if _server_up():
        return
    print("Starting Ollama.")
    subprocess.Popen(
        [binary, "serve"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(40):
        if _server_up():
            return
        time.sleep(0.25)
    raise SystemExit("Ollama did not start. Open the Ollama app, then run install.py again.")


def _warm(binary: str) -> None:
    print("Loading the model once, so the first paste does not pay the whole load.")
    payload = json.dumps(
        {"model": GEMMA_MODEL, "prompt": "ok", "stream": False, "options": {"num_predict": 1}}
    ).encode()
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=180):
            return
    except (OSError, urllib.error.URLError) as exc:
        print(f"The model is downloaded, but the warm-up request failed: {exc}")
        print(f"You can load it later with: {binary} run {GEMMA_MODEL}")
