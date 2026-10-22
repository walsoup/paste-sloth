"""Config file values lose to PASTE_SLOTH_* and beat the generic OpenAI variables."""

from pathlib import Path

from paste_sloth.config import Config


def test_env_overrides_file_and_openai_vars_are_the_fallback(tmp_path: Path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text(
        'base_url = "http://file.example/v1"\napi_key = "file-key"\nmodel = "file-model"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("PASTE_SLOTH_MODEL", "env-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://openai.example/v1")
    monkeypatch.delenv("PASTE_SLOTH_BASE_URL", raising=False)
    monkeypatch.delenv("PASTE_SLOTH_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    loaded = Config.load(path)
    assert loaded.model == "env-model"
    assert loaded.base_url == "http://file.example/v1"
    assert loaded.api_key == "file-key"
    assert loaded.paste_keys == "ctrl+v"
    assert loaded.max_chars == 20000


def test_openai_variables_fill_in_when_the_file_says_nothing(tmp_path: Path, monkeypatch):
    for name in ("PASTE_SLOTH_BASE_URL", "PASTE_SLOTH_API_KEY", "PASTE_SLOTH_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://openai.example/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    loaded = Config.load(tmp_path / "missing.toml")
    assert loaded.base_url == "http://openai.example/v1"
    assert loaded.api_key == "sk-test"
    assert loaded.model == "your-model"
