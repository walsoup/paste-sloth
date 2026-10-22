# paste-sloth

Copy the way you already do. When the text is a mess, press **Ctrl+Space+V** in the app you are pasting into. About a second later the restructured text is pasted there.

You do not open a chat, and you do not add "please just the formatted text". The shortcut is awkward on purpose, so it never fires while you are typing.

```text
name,score,city
ada,10,lagos
grace,12,accra
```

Ctrl+Space+V, and you get a table (or JSON, or cleaned log lines) in the same place.

## Install

macOS or Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/walsoup/paste-sloth/main/install.sh | bash
```

Windows PowerShell:

```powershell
irm https://raw.githubusercontent.com/walsoup/paste-sloth/main/install.ps1 | iex
```

That downloads paste-sloth, finds Python 3.11 or newer, makes a `.venv`, and opens a menu. Enter on the first line asks for an OpenAI-compatible endpoint, key, and model. Down arrow, then Enter, installs [Ollama](https://ollama.com) if it is missing and downloads Gemma 4 E2B at 1-bit (`IQ1_S`, about 2.4 GB), then points paste-sloth at `http://127.0.0.1:11434/v1`. Google does not publish a 1-bit file, so this is an importance-matrix quant of their instruction-tuned weights.

The same command writes an autostart entry:

- Linux: `~/.config/autostart/paste-sloth.desktop`
- Windows: the Startup folder
- macOS: `~/Library/LaunchAgents/com.paste-sloth.plist` (untested)

Edit the config, then start it:

```bash
paste-sloth run
```

Ctrl+Space+Esc releases the keyboard and exits. On Linux the keys are also released if the process crashes.

## Config

`~/.config/paste-sloth/config.toml` on Linux:

```toml
base_url = "http://localhost:11434/v1"
api_key = "anything"
model = "your-model"
style = "markdown"
timeout_s = 15
max_chars = 20000
paste_keys = "ctrl+v"
```

`base_url` is any OpenAI-compatible server: Ollama, llama.cpp, LM Studio, vLLM, or a hosted API. Clipboard text is sent there. A local server keeps it on the machine.

`PASTE_SLOTH_BASE_URL`, `PASTE_SLOTH_API_KEY`, `PASTE_SLOTH_MODEL`, `PASTE_SLOTH_STYLE`, `PASTE_SLOTH_TIMEOUT_S`, `PASTE_SLOTH_MAX_CHARS`, and `PASTE_SLOTH_PASTE_KEYS` override the file. If the file has no address or key, `OPENAI_BASE_URL` and `OPENAI_API_KEY` are used.

`paste-sloth clean` restructures the clipboard once and prints the result. It does not listen for the shortcut. That is the easy way to check the model before involving the keyboard.

## The shortcut

Hold Ctrl, press Space, and press V before you let Space up. Ctrl is delivered normally. Space is held back so the app does not see it yet.

- V while Ctrl and Space are still down: the clipboard is restructured and pasted. Space and V never reach the app, so you do not get a raw paste.
- Space released, or any other key, before V: the held Space is replayed. Autocomplete and input-method switching still work. They open when you release Space instead of when you press it.
- A second press while a request is in flight is ignored.

The reply is checked before it touches the clipboard. A wrapping code fence and a one-line preamble ("Here is...") are removed. If the reply contains a number that was not in the copied text, it is tried once more and then dropped. Numbers that the model deletes are allowed, so timestamps can come off a log. Ordered-list markers it adds (`1.`, `2.`) are not treated as data.

## Linux

This machine is GNOME on Wayland (Zorin). Wayland does not let a normal app watch every key or type into other windows, and desktop shortcut settings cannot express Ctrl+Space+V because Space is not a modifier.

paste-sloth reads keyboard devices with evdev and types the paste through a virtual keyboard (`/dev/uinput`), the same shape of tool as keyd or input-remapper. That needs a one-time setup. `paste-sloth setup` prints it:

```bash
sudo usermod -aG input "$USER"
echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/99-paste-sloth.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
# log out and back in
```

The `input` group can see every keystroke. That is required for this kind of shortcut on Wayland. Start `paste-sloth run` while you are not holding a key.

What was checked here, before that setup (sudo needs a password, so it was not applied):

- `wl-copy` / `wl-paste` work from a detached process and from a `systemd --user` service, so a background paste-sloth can read and write the clipboard. `xclip` is not installed and is not required.
- `/dev/uinput` is `root:root` mode `600`, and this user is not in the `input` group. A live Ctrl+V from the virtual keyboard could not be confirmed until the commands above are run and you log back in.

Terminals on Linux paste with Ctrl+Shift+V, not Ctrl+V. Set `paste_keys = "ctrl+shift+v"` if that is where you paste, or `"shift+insert"` to also fill the primary selection (the virtual keyboard still has to be confirmed on your session). On macOS the paste itself is sent as Cmd instead of Ctrl. The trigger chord stays Ctrl+Space+V.

## Windows and macOS

Those use pynput: `win32_event_filter` plus `suppress_event()` on Windows, and `darwin_intercept` returning `None` on macOS. Neither has been run here. macOS will ask for Accessibility and Input Monitoring, and Ctrl+Space may already be bound to switching input sources.

## Demo

`demo.gif` is `paste-sloth clean` against a local fake of the OpenAI API: messy comma-separated text in, a markdown table out, and no chat window.

![paste-sloth clean turning a comma-separated list into a markdown table](demo.gif)
