"""The installer menu and the config it writes."""

from paste_sloth.config import Config, write_endpoint
from paste_sloth.installer import GEMMA_MODEL, OLLAMA_BASE, apply_key, main, ollama_install_command, render_menu


def test_enter_keeps_the_bring_your_own_key_row():
    index, chosen = apply_key(0, "enter")
    assert index == 0
    assert chosen


def test_down_then_enter_selects_gemma():
    index, chosen = apply_key(0, "down")
    assert index == 1
    assert not chosen
    index, chosen = apply_key(index, "enter")
    assert index == 1
    assert chosen


def test_down_stops_on_the_last_row():
    assert apply_key(1, "down") == (1, False)
    assert apply_key(0, "up") == (0, False)


def test_number_keys_jump_to_a_row():
    assert apply_key(1, "1") == (0, True)
    assert apply_key(0, "2") == (1, True)


def test_menu_marks_only_the_selected_row():
    text = render_menu(1)
    selected = [line for line in text.splitlines() if line.startswith("  >")]
    assert selected == ["  > Install Gemma 4 E2B, 1-bit, on this machine"]
    assert any(line.startswith("   ") and "endpoint" in line for line in text.splitlines())
    assert "1-bit" in text


def test_each_platform_has_an_ollama_install_command():
    assert ollama_install_command("linux")[0] == "sudo"
    assert ollama_install_command("darwin")[:2] == ["brew", "install"]
    assert "Ollama.Ollama" in ollama_install_command("win32")
    assert ollama_install_command("freebsd") is None


def test_gemma_model_is_the_one_bit_quant():
    assert GEMMA_MODEL.endswith(":IQ1_S")
    assert "gemma-4-E2B" in GEMMA_MODEL


def test_write_endpoint_keeps_paste_settings(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text('style = "csv"\npaste_keys = "ctrl+shift+v"\ntimeout_s = 9\n', encoding="utf-8")
    for name in (
        "PASTE_SLOTH_BASE_URL",
        "PASTE_SLOTH_API_KEY",
        "PASTE_SLOTH_MODEL",
        "PASTE_SLOTH_STYLE",
        "PASTE_SLOTH_PASTE_KEYS",
        "PASTE_SLOTH_TIMEOUT_S",
        "OPENAI_BASE_URL",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    write_endpoint(OLLAMA_BASE, 'key "quoted"', GEMMA_MODEL, path)
    loaded = Config.load(path)
    assert loaded.base_url == OLLAMA_BASE
    assert loaded.api_key == 'key "quoted"'
    assert loaded.model == GEMMA_MODEL
    assert loaded.style == "csv"
    assert loaded.paste_keys == "ctrl+shift+v"
    assert loaded.timeout_s == 9


def test_byok_flag_writes_config_and_skips_the_default_template(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    monkeypatch.setattr("paste_sloth.config.config_path", lambda: path)
    monkeypatch.setattr("paste_sloth.installer.install_autostart", lambda **kwargs: kwargs and 0)
    code = main(
        ["--byok", "--base-url", "http://example.test/v1", "--api-key", "secret", "--model", "any-model"],
        ensure=False,
    )
    assert code == 0
    loaded = Config.load(path)
    assert loaded.base_url == "http://example.test/v1"
    assert loaded.api_key == "secret"
    assert loaded.model == "any-model"
