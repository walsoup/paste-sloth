"""Record demo.gif from a real `paste-sloth clean` against a local fake API."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "name,score,city\nada,10,lagos\ngrace,12,accra\n"
RESULT = "| name | score | city |\n| --- | --- | --- |\n| ada | 10 | lagos |\n| grace | 12 | accra |"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        body = {
            "choices": [{"message": {"role": "assistant", "content": "Here is the table:\n\n```markdown\n" + RESULT + "\n```"}}]
        }
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, _format, *_args):
        return


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    previous = subprocess.run(
        ["timeout", "1", "wl-paste", "--no-newline"],
        capture_output=True,
        check=False,
    )
    env = os.environ.copy()
    env["PASTE_SLOTH_BASE_URL"] = f"http://127.0.0.1:{port}/v1"
    env["PASTE_SLOTH_API_KEY"] = "demo"
    env["PASTE_SLOTH_MODEL"] = "demo"
    try:
        subprocess.run(["wl-copy"], input=SOURCE.encode(), check=True, env=env)
        completed = subprocess.run(
            [sys.executable, "-m", "paste_sloth", "clean"],
            capture_output=True,
            env=env,
            check=False,
        )
    finally:
        server.shutdown()
        if previous.returncode == 0:
            subprocess.run(["wl-copy"], input=previous.stdout, check=False)
        else:
            subprocess.run(["wl-copy", "--clear"], check=False)
    if completed.returncode != 0:
        sys.stderr.write(completed.stderr.decode())
        raise SystemExit(completed.returncode)
    output = completed.stdout.decode()
    if RESULT not in output:
        sys.stderr.write(output)
        raise SystemExit("clean output did not contain the table")
    _write_gif(ROOT / "demo.gif", output)
    print(f"wrote {ROOT / 'demo.gif'}")


def _write_gif(path: Path, output: str) -> None:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 22)
    frames = [
        _frame(font, "clipboard", SOURCE.rstrip("\n"), "#c8d0d8"),
        _frame(font, "$ paste-sloth clean", "same model call as Ctrl+Space+V", "#f0d8a8"),
        _frame(font, "clipboard, rewritten", output.rstrip("\n"), "#b7e0c2"),
    ]
    duration = [1200, 900, 2200]
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=duration,
        loop=0,
        disposal=2,
    )


def _frame(font, title: str, body: str, accent: str) -> Image.Image:
    image = Image.new("RGB", (760, 280), "#1c1f24")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 760, 42), fill="#111418")
    draw.text((18, 10), title, font=font, fill=accent)
    draw.text((18, 64), body, font=font, fill="#e7ecf1", spacing=6)
    return image


if __name__ == "__main__":
    main()
