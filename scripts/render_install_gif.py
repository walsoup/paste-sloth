"""Draw install.gif from the installer menu, so the README clip matches the real text."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from paste_sloth.installer import render_menu

WIDTH = 980
HEIGHT = 640
BAR = 36
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BG = "#12151a"
WINDOW = "#1c1f24"
BAR_COLOR = "#111418"
TEXT = "#e7ecf1"
DIM = "#8b939c"
CYAN = "#7fd3e0"
GREEN = "#b7e0c2"
PROMPT = "#9dce8a"
DOTS = ("#ff5f57", "#febc2e", "#28c840")
COMMAND = "curl -fsSL https://raw.githubusercontent.com/walsoup/paste-sloth/main/install.sh | bash"


def main() -> None:
    font = ImageFont.truetype(FONT_PATH, 15)
    frames: list[Image.Image] = []
    durations: list[int] = []

    def add(image: Image.Image, ms: int) -> None:
        frames.append(image)
        durations.append(ms)

    for height in (52, 160, 300, HEIGHT - 48):
        add(_stage(font, height, ["$ "], cursor=True), 140)
    typed = ""
    step = 14
    for end in range(step, len(COMMAND) + step, step):
        typed = COMMAND[:end]
        add(_stage(font, HEIGHT - 48, [f"$ {typed}"], cursor=True), 90)
    add(_stage(font, HEIGHT - 48, [f"$ {COMMAND}"], cursor=False), 500)
    add(_menu_frame(font, 0), 1400)
    add(_menu_frame(font, 1), 1400)
    done = _menu_lines(1)
    done.extend(
        [
            "",
            "Wrote ~/.config/paste-sloth/config.toml",
            "http://127.0.0.1:11434/v1",
            "Gemma 4 E2B, 1-bit",
        ]
    )
    add(_stage(font, HEIGHT - 48, done, cursor=False), 2200)

    path = ROOT / "install.gif"
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        disposal=2,
        optimize=True,
    )
    print(f"wrote {path} ({path.stat().st_size} bytes, {len(frames)} frames)")


def _menu_frame(font, index: int) -> Image.Image:
    return _stage(font, HEIGHT - 48, _menu_lines(index), cursor=False)


def _menu_lines(index: int) -> list[str]:
    return ["$ " + COMMAND, "", *render_menu(index).splitlines()]


def _stage(font, window_height: int, lines: list[str], *, cursor: bool) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    left = 28
    top = (HEIGHT - window_height) // 2
    right = WIDTH - 28
    bottom = top + window_height
    draw.rounded_rectangle((left, top, right, bottom), radius=10, fill=WINDOW)
    draw.rectangle((left, top + BAR, right, top + BAR + 8), fill=WINDOW)
    draw.rounded_rectangle((left, top, right, top + BAR), radius=10, fill=BAR_COLOR)
    draw.rectangle((left, top + BAR // 2, right, top + BAR), fill=BAR_COLOR)
    for index, color in enumerate(DOTS):
        cx = left + 18 + index * 18
        draw.ellipse((cx, top + 12, cx + 12, top + 24), fill=color)
    draw.text((left + 78, top + 8), "terminal", font=font, fill=DIM)
    y = top + BAR + 16
    for line_index, line in enumerate(lines):
        if y > bottom - 28:
            break
        show_cursor = cursor and line_index == len(lines) - 1
        _draw_line(draw, font, left + 18, y, line, show_cursor)
        y += 22
    return image


def _draw_line(draw, font, x: int, y: int, line: str, cursor: bool) -> None:
    if line.startswith("$ "):
        draw.text((x, y), "$", font=font, fill=PROMPT)
        rest = line[1:]
        draw.text((x + font.getlength("$"), y), rest, font=font, fill=TEXT)
        if cursor:
            caret = x + font.getlength(line)
            draw.rectangle((caret + 2, y + 2, caret + 12, y + 20), fill=TEXT)
        return
    fill = TEXT
    if line == "paste-sloth":
        fill = "#f0d8a8"
    elif line.startswith("  >"):
        fill = CYAN
    elif line.startswith("      ") or line.startswith("up and down"):
        fill = DIM
    elif line.startswith("Wrote") or line.startswith("http") or line.startswith("Gemma"):
        fill = GREEN
    draw.text((x, y), line, font=font, fill=fill)


if __name__ == "__main__":
    main()
