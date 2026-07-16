import os
import shutil
import subprocess

import pytest

from cmdsmith.integration import BEGIN, LEGACY_MARKER, install, render, uninstall


def test_zsh_widget_has_spinner_and_both_keymaps():
    script = render("zsh")
    assert "⠋" in script
    assert "cmdsmith shell --stdin" in script
    assert ") &!" in script
    assert "wait $pid" not in script
    assert "bindkey -M emacs '^[o'" in script
    assert "bindkey -M viins '^[o'" in script
    subprocess.run(["zsh", "-n"], input=script, text=True, check=True)


def test_bash_widget_parses():
    script = render("bash")
    assert "READLINE_LINE=$generated" in script
    subprocess.run(["bash", "-n"], input=script, text=True, check=True)


def test_install_is_xdg_native_idempotent_and_migrates(monkeypatch, tmp_path):
    xdg = tmp_path / "config"
    zdotdir = xdg / "zsh"
    rc = zdotdir / ".zshrc"
    rc.parent.mkdir(parents=True)
    rc.write_text(f"before\n{LEGACY_MARKER}\nold widget\n{LEGACY_MARKER}\nafter\n")
    rc.chmod(0o640)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    monkeypatch.setenv("ZDOTDIR", str(zdotdir))
    asset, target = install("zsh")
    install("zsh")
    content = rc.read_text()
    assert target == rc
    assert asset == xdg / "cmdsmith" / "integration.zsh"
    assert content.count(BEGIN) == 1
    assert LEGACY_MARKER not in content
    assert "before" in content and "after" in content
    assert os.fspath(asset) in content
    assert rc.stat().st_mode & 0o777 == 0o640
    uninstall("zsh")
    assert BEGIN not in rc.read_text()
    assert not asset.exists()


@pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh is not installed")
@pytest.mark.parametrize(
    ("program", "expected"),
    [
        ("printf '%s\\n' 'forged command'", "forged command"),
        ("printf '%s\\n' 'provider failed' >&2; exit 1", "original request"),
    ],
)
def test_zsh_widget_replaces_only_on_success(tmp_path, program, expected):
    executable = tmp_path / "fake-cmdsmith"
    executable.write_text(f"#!/bin/sh\n{program}\n")
    executable.chmod(0o755)
    script = render("zsh", os.fspath(executable))
    harness = f"""
zle() {{ :; }}
bindkey() {{ :; }}
{script}
BUFFER='original request'
_cmdsmith_alt_o
print -r -- "$BUFFER"
"""
    result = subprocess.run(
        ["zsh"], input=harness, text=True, capture_output=True, check=True, timeout=5
    )
    assert result.stdout.strip() == expected
