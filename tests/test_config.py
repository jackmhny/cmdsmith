import pytest

from cmdsmith.config import ConfigError, initialize, load_settings


def test_clean_defaults_are_xdg_native(tmp_path):
    environment = {
        "HOME": str(tmp_path / "home"),
        "XDG_CONFIG_HOME": str(tmp_path / "xdg"),
        "OPENAI_API_KEY": "secret",
    }
    settings = load_settings(environment=environment)
    assert settings.path == tmp_path / "xdg" / "cmdsmith" / "config.toml"
    assert settings.model == "gpt-5.6-luna"
    assert settings.api_style == "responses"
    assert settings.api_key == "secret"
    assert not settings.path.exists()


def test_named_profile_and_environment_overrides(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        """default_profile = "local"
model = "global-model"
[profiles.local]
base_url = "http://localhost:11434/v1"
api_style = "chat"
api_key_env = ""
model = "local-model"
"""
    )
    settings = load_settings(
        path=path,
        environment={"CMDSMITH_MODEL": "one-off-model"},
    )
    assert settings.profile == "local"
    assert settings.model == "one-off-model"
    assert settings.base_url == "http://localhost:11434/v1"
    assert settings.api_style == "chat"
    assert settings.api_key is None


def test_unknown_profile_is_a_friendly_error(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[profiles.work]\nbase_url = "https://example.test/v1"\n')
    with pytest.raises(ConfigError, match="Unknown profile"):
        load_settings(path=path, profile="missing", environment={})


def test_initialize_is_atomic_and_refuses_overwrite(tmp_path):
    path = tmp_path / "nested" / "config.toml"
    assert initialize(path) == path
    assert "[profiles.openai]" in path.read_text()
    with pytest.raises(ConfigError, match="already exists"):
        initialize(path)
    initialize(path, force=True)
