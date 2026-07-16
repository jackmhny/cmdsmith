import json
import os
import subprocess
import sys

from cmdsmith.cli import _clean_command


def environment(tmp_path, base_url):
    env = os.environ.copy()
    env.update(
        HOME=str(tmp_path / "home"),
        XDG_CONFIG_HOME=str(tmp_path / "config"),
        CMDSMITH_BASE_URL=base_url,
        CMDSMITH_API_KEY="test-key",
        CMDSMITH_MODEL="luna-or-any-future-model",
        CMDSMITH_RETRIES="0",
    )
    env.pop("CMDSMITH_CONFIG", None)
    return env


def test_bare_prompt_is_shell_generation(provider_server, tmp_path):
    server, base_url = provider_server
    server.document = {"output_text": "```sh\ntree -I '__pycache__'\n```"}
    result = subprocess.run(
        [sys.executable, "-m", "cmdsmith", "show tree without pycache"],
        cwd=tmp_path,
        env=environment(tmp_path, base_url),
        text=True,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0
    assert result.stdout == "tree -I '__pycache__'\n"
    assert result.stderr == ""
    assert not (tmp_path / "config" / "cmdsmith" / "config.toml").exists()


def test_json_output_contains_latency(provider_server, tmp_path):
    server, base_url = provider_server
    server.document = {"output_text": "pwd"}
    result = subprocess.run(
        [sys.executable, "-m", "cmdsmith", "shell", "--json", "where am I"],
        cwd=tmp_path,
        env=environment(tmp_path, base_url),
        text=True,
        capture_output=True,
    )
    document = json.loads(result.stdout)
    assert document["text"] == "pwd"
    assert document["model"] == "luna-or-any-future-model"
    assert isinstance(document["elapsed_ms"], int)


def test_error_has_no_traceback(provider_server, tmp_path):
    server, base_url = provider_server
    server.status = 401
    server.document = {"error": {"message": "bad key"}}
    result = subprocess.run(
        [sys.executable, "-m", "cmdsmith", "hello"],
        cwd=tmp_path,
        env=environment(tmp_path, base_url),
        text=True,
        capture_output=True,
    )
    assert result.returncode == 1
    assert "HTTP 401: bad key" in result.stderr
    assert "Traceback" not in result.stderr


def test_command_cleanup_handles_common_model_wrappers():
    assert _clean_command("```zsh\nls -la\n```") == "ls -la"
    assert _clean_command("$ git status") == "git status"


def test_import_has_no_third_party_runtime_dependencies(tmp_path):
    code = "import cmdsmith.cli; import sys; assert 'openai' not in sys.modules and 'rich' not in sys.modules and 'typer' not in sys.modules"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr


def test_doctor_never_prints_the_credential(tmp_path):
    environment = os.environ.copy()
    environment.update(
        HOME=str(tmp_path),
        XDG_CONFIG_HOME=str(tmp_path / "config"),
        CMDSMITH_API_KEY="super-secret-value",
    )
    result = subprocess.run(
        [sys.executable, "-m", "cmdsmith", "doctor"],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
    )
    assert "super-secret-value" not in result.stdout
    assert "credential" in result.stdout
    assert "set" in result.stdout
