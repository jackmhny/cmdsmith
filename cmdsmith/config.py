"""Small, explicit, XDG-native configuration for cmdsmith."""

from __future__ import annotations

import os
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


class ConfigError(Exception):
    pass


def config_dir(environment: Mapping[str, str] = os.environ) -> Path:
    if value := environment.get("CMDSMITH_CONFIG_DIR"):
        return Path(value).expanduser()
    if value := environment.get("XDG_CONFIG_HOME"):
        return Path(value).expanduser() / "cmdsmith"
    return Path.home() / ".config" / "cmdsmith"


def config_path(environment: Mapping[str, str] = os.environ) -> Path:
    if value := environment.get("CMDSMITH_CONFIG"):
        return Path(value).expanduser()
    return config_dir(environment) / "config.toml"


@dataclass(frozen=True)
class Settings:
    profile: str
    model: str
    base_url: str
    api_style: str
    api_key_env: str
    api_key: str | None
    timeout: float
    retries: int
    max_output_tokens: int
    reasoning_effort: str
    verbosity: str
    path: Path

    @property
    def endpoint_label(self) -> str:
        return self.base_url.removesuffix("/v1")


def _read(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open("rb") as file:
            value = tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"Could not read {path}: {error}") from error
    if not isinstance(value, dict):
        raise ConfigError(f"Expected a TOML table in {path}")
    return value


def load_settings(
    *,
    profile: str | None = None,
    model: str | None = None,
    environment: Mapping[str, str] = os.environ,
    path: Path | None = None,
) -> Settings:
    path = path or config_path(environment)
    document = _read(path)
    profile_name = (
        profile
        or environment.get("CMDSMITH_PROFILE")
        or document.get("default_profile")
        or "openai"
    )
    profiles = document.get("profiles", {})
    if profiles and not isinstance(profiles, dict):
        raise ConfigError("profiles must be a TOML table")
    selected = profiles.get(profile_name, {}) if isinstance(profiles, dict) else {}
    if profiles and profile_name not in profiles and profile_name != "openai":
        raise ConfigError(f'Unknown profile "{profile_name}" in {path}')
    if not isinstance(selected, dict):
        raise ConfigError(f'Profile "{profile_name}" must be a TOML table')

    def value(env_key: str, key: str, default: Any) -> Any:
        return environment.get(env_key, selected.get(key, document.get(key, default)))

    api_key_env = str(value("CMDSMITH_API_KEY_ENV", "api_key_env", "OPENAI_API_KEY"))
    api_key = environment.get("CMDSMITH_API_KEY")
    if api_key is None and api_key_env:
        api_key = environment.get(api_key_env)
    api_style = str(value("CMDSMITH_API_STYLE", "api_style", "responses")).lower()
    aliases = {
        "response": "responses",
        "chat-completions": "chat",
        "chat_completions": "chat",
    }
    api_style = aliases.get(api_style, api_style)
    if api_style not in {"responses", "chat"}:
        raise ConfigError("api_style must be responses or chat")

    try:
        settings = Settings(
            profile=str(profile_name),
            model=str(
                model
                or environment.get("CMDSMITH_MODEL")
                or selected.get("model")
                or document.get("model")
                or "gpt-5.6-luna"
            ),
            base_url=str(
                value("CMDSMITH_BASE_URL", "base_url", "https://api.openai.com/v1")
            ).rstrip("/"),
            api_style=api_style,
            api_key_env=api_key_env,
            api_key=api_key,
            timeout=float(value("CMDSMITH_TIMEOUT", "timeout", 20)),
            retries=int(value("CMDSMITH_RETRIES", "retries", 1)),
            max_output_tokens=int(
                value("CMDSMITH_MAX_OUTPUT_TOKENS", "max_output_tokens", 384)
            ),
            reasoning_effort=str(
                value("CMDSMITH_REASONING_EFFORT", "reasoning_effort", "none")
            ),
            verbosity=str(value("CMDSMITH_VERBOSITY", "verbosity", "low")),
            path=path,
        )
    except (TypeError, ValueError) as error:
        raise ConfigError(f"Invalid value in {path}: {error}") from error
    if settings.timeout <= 0 or settings.retries < 0 or settings.max_output_tokens < 1:
        raise ConfigError(
            "timeout and max_output_tokens must be positive; retries cannot be negative"
        )
    return settings


CONFIG_TEMPLATE = """# cmdsmith configuration
# Environment variables named CMDSMITH_* override these values.

default_profile = "openai"
model = "gpt-5.6-luna"
timeout = 20
retries = 1
max_output_tokens = 384
reasoning_effort = "none"
verbosity = "low"

[profiles.openai]
base_url = "https://api.openai.com/v1"
api_style = "responses"
api_key_env = "OPENAI_API_KEY"

# Example local/compatible provider:
# [profiles.local]
# base_url = "http://127.0.0.1:11434/v1"
# api_style = "chat"
# api_key_env = ""
# model = "my-local-model"
"""


def initialize(path: Path | None = None, *, force: bool = False) -> Path:
    path = path or config_path()
    if path.exists() and not force:
        raise ConfigError(f"Config already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=".config.", dir=path.parent, text=True
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(CONFIG_TEMPLATE)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path
