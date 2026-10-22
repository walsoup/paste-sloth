#!/usr/bin/env bash
# macOS and Linux:
#   curl -fsSL https://raw.githubusercontent.com/walsoup/paste-sloth/main/install.sh | bash
set -euo pipefail

REPO_TARBALL="${PASTE_SLOTH_TARBALL:-https://github.com/walsoup/paste-sloth/archive/refs/heads/main.tar.gz}"

if [ -t 1 ]; then
  BOLD=$'\033[1m'
  DIM=$'\033[2m'
  RED=$'\033[31m'
  RESET=$'\033[0m'
else
  BOLD=""
  DIM=""
  RED=""
  RESET=""
fi

say() { printf '%s\n' "$*"; }
fail() { printf '%s%s%s\n' "$RED" "$*" "$RESET" >&2; exit 1; }

# A piped `curl | bash` has no file on disk and no keyboard on stdin.
# Download the project, then run that copy. The keyboard is /dev/tty.
script_dir=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
if [ -z "$script_dir" ] || [ ! -f "$script_dir/pyproject.toml" ]; then
  say "${BOLD}paste-sloth${RESET}"
  dest="${PASTE_SLOTH_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/paste-sloth}"
  say "Downloading into $dest"
  tmp="$(mktemp -d)"
  curl -fsSL "$REPO_TARBALL" | tar -xz -C "$tmp"
  src=""
  for dir in "$tmp"/*/; do
    src="${dir%/}"
    break
  done
  if [ -z "$src" ] || [ ! -f "$src/pyproject.toml" ]; then
    rm -rf "$tmp"
    fail "The download did not contain paste-sloth."
  fi
  mkdir -p "$dest"
  cp -a "$src/." "$dest/"
  rm -rf "$tmp"
  exec bash "$dest/install.sh" "$@"
fi

ROOT="$script_dir"
cd "$ROOT"

say "${BOLD}paste-sloth${RESET}"
say "${DIM}Copy as usual. Ctrl+Space+V pastes the reformatted text.${RESET}"
say ""

python_ok() {
  "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1
}

find_python() {
  local candidate
  for candidate in python3.13 python3.12 python3.11 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 && python_ok "$candidate"; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}

case "$(uname -s)" in
  Darwin)
    PYTHON_HINT="Install Python 3.12 from https://www.python.org/downloads/ or with: brew install python@3.12"
    VENV_PY="$ROOT/.venv/bin/python"
    ;;
  Linux)
    PYTHON_HINT="Install Python 3.11 or newer, including the venv module (on Debian and Ubuntu: sudo apt install python3 python3-venv)."
    VENV_PY="$ROOT/.venv/bin/python"
    ;;
  MINGW*|MSYS*|CYGWIN*)
    PYTHON_HINT="From PowerShell, paste: irm https://raw.githubusercontent.com/walsoup/paste-sloth/main/install.ps1 | iex"
    VENV_PY="$ROOT/.venv/Scripts/python.exe"
    ;;
  *)
    PYTHON_HINT="Install Python 3.11 or newer and run this again."
    VENV_PY="$ROOT/.venv/bin/python"
    ;;
esac

if [ ! -x "$VENV_PY" ] || ! python_ok "$VENV_PY"; then
  BASE="$(find_python)" || fail "Python 3.11 or newer was not found. $PYTHON_HINT"
  say "Creating a virtual environment with $BASE"
  "$BASE" -m venv "$ROOT/.venv" || fail "Could not create $ROOT/.venv. $PYTHON_HINT"
fi

say "Opening the installer."
say ""

if (exec < /dev/tty) >/dev/null 2>&1; then
  exec "$VENV_PY" "$ROOT/install.py" "$@" < /dev/tty
fi
exec "$VENV_PY" "$ROOT/install.py" "$@"
