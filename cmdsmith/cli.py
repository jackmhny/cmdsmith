"""The cmdsmith command-line experience."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .client import ProviderClient, ProviderError
from .config import ConfigError, config_path, initialize, load_settings
from .integration import (
    IntegrationError,
    asset_path,
    detect_shell,
    install,
    is_installed,
    rc_path,
    uninstall,
)

COMMANDS = {
    "shell",
    "ask",
    "explain",
    "models",
    "doctor",
    "config",
    "install",
    "uninstall",
}


def _color(code: str, text: str) -> str:
    if not sys.stdout.isatty() or os.getenv("NO_COLOR") is not None:
        return text
    return f"\x1b[{code}m{text}\x1b[0m"


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--model", help="model ID (no registry or allowlist)")
    parser.add_argument("--profile", help="provider profile from config.toml")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cmdsmith",
        description="Forge commands, keep control.",
    )
    parser.add_argument(
        "--version", action="version", version=f"cmdsmith {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    shell = subparsers.add_parser("shell", help="generate one shell command")
    _common(shell)
    shell.add_argument("prompt", nargs="*")
    shell.add_argument(
        "--stdin", action="store_true", help="read the prompt from stdin"
    )
    shell.add_argument(
        "--copy", action="store_true", help="copy the command to the clipboard"
    )
    shell.add_argument(
        "--json", action="store_true", help="emit machine-readable metadata"
    )

    ask = subparsers.add_parser("ask", help="ask a concise terminal-oriented question")
    _common(ask)
    ask.add_argument("prompt", nargs="*")
    ask.add_argument("--no-stream", action="store_true")
    ask.add_argument("--json", action="store_true")

    explain = subparsers.add_parser(
        "explain", help="explain a shell command and its risks"
    )
    _common(explain)
    explain.add_argument("prompt", nargs="*")
    explain.add_argument("--no-stream", action="store_true")
    explain.add_argument("--json", action="store_true")

    models = subparsers.add_parser("models", help="list live models from the provider")
    _common(models)
    models.add_argument("--match", help="only show model IDs containing this text")

    doctor = subparsers.add_parser(
        "doctor", help="inspect setup without revealing secrets"
    )
    _common(doctor)
    doctor.add_argument(
        "--network", action="store_true", help="also query the model endpoint"
    )

    config = subparsers.add_parser("config", help="show, create, or edit config.toml")
    config.add_argument(
        "action", choices=("show", "path", "init", "edit"), nargs="?", default="show"
    )
    config.add_argument(
        "--force", action="store_true", help="replace an existing config on init"
    )

    install_parser = subparsers.add_parser(
        "install", help="install the Alt+O shell widget"
    )
    install_parser.add_argument("shell", choices=("zsh", "bash"), nargs="?")
    install_parser.add_argument("--rc", type=Path, help="startup file override")

    uninstall_parser = subparsers.add_parser(
        "uninstall", help="remove the shell widget"
    )
    uninstall_parser.add_argument("shell", choices=("zsh", "bash"), nargs="?")
    uninstall_parser.add_argument("--rc", type=Path, help="startup file override")
    return parser


def _normalize_argv(argv: Sequence[str]) -> list[str]:
    values = list(argv)
    if not values:
        return values
    if values[0] not in COMMANDS and values[0] not in {"-h", "--help", "--version"}:
        return ["shell", *values]
    return values


def _prompt(parts: Sequence[str], *, force_stdin: bool = False) -> str:
    argument = " ".join(parts).strip()
    piped = force_stdin or not sys.stdin.isatty()
    stdin = sys.stdin.read().strip() if piped else ""
    if stdin and argument:
        return f"{stdin}\n\n{argument}"
    prompt = stdin or argument
    if not prompt:
        raise ConfigError("A prompt is required")
    return prompt


def _clean_command(text: str) -> str:
    value = text.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if lines and lines[0].startswith("```"):
            lines.pop(0)
        if lines and lines[-1].strip() == "```":
            lines.pop()
        value = "\n".join(lines).strip()
    if value.startswith("$ "):
        value = value[2:].lstrip()
    return value


def _copy(text: str) -> str:
    candidates: list[tuple[str, list[str]]] = []
    if sys.platform == "darwin":
        candidates.append(("pbcopy", ["pbcopy"]))
    elif os.name == "nt":
        candidates.append(("clip", ["clip"]))
    else:
        if os.getenv("WAYLAND_DISPLAY"):
            candidates.append(("wl-copy", ["wl-copy"]))
        candidates.extend(
            (
                ("xclip", ["xclip", "-selection", "clipboard"]),
                ("xsel", ["xsel", "--clipboard", "--input"]),
            )
        )
    for executable, command in candidates:
        if shutil.which(executable):
            subprocess.run(command, input=text, text=True, check=True)
            return executable
    raise ConfigError("No clipboard helper found (install wl-copy, xclip, or xsel)")


def _settings(args: argparse.Namespace):
    return load_settings(
        profile=getattr(args, "profile", None), model=getattr(args, "model", None)
    )


def _generate(args: argparse.Namespace, mode: str) -> int:
    prompt = _prompt(args.prompt, force_stdin=getattr(args, "stdin", False))
    settings = _settings(args)
    client = ProviderClient(settings)
    use_stream = mode != "shell" and not args.no_stream and not args.json
    if use_stream:
        wrote = False
        for chunk in client.stream(prompt, mode):
            print(chunk, end="", flush=True)
            wrote = wrote or bool(chunk)
        if wrote:
            print()
        return 0
    result = client.complete(prompt, mode)
    text = _clean_command(result.text) if mode == "shell" else result.text
    if getattr(args, "copy", False):
        helper = _copy(text)
        print(_color("2", f"copied with {helper}"), file=sys.stderr)
    if args.json:
        print(
            json.dumps(
                {"text": text, "model": result.model, "elapsed_ms": result.elapsed_ms}
            )
        )
    else:
        print(text)
    return 0


def _doctor(args: argparse.Namespace) -> int:
    settings = _settings(args)
    shell = Path(os.getenv("SHELL", "unknown")).name
    rows = [
        (True, "version", __version__),
        (
            True,
            "config",
            str(settings.path) + (" (defaults)" if not settings.path.exists() else ""),
        ),
        (True, "profile", settings.profile),
        (True, "model", settings.model),
        (True, "API", f"{settings.api_style} · {settings.base_url}"),
        (
            bool(settings.api_key) or "api.openai.com" not in settings.base_url,
            "credential",
            f"{settings.api_key_env or 'not required'} ({'set' if settings.api_key else 'missing'})",
        ),
        (
            shutil.which("cmdsmith") is not None,
            "command",
            shutil.which("cmdsmith") or "not installed",
        ),
    ]
    if shell in {"zsh", "bash"}:
        rows.append(
            (is_installed(shell), "Alt+O", f"{rc_path(shell)} → {asset_path(shell)}")
        )
    if args.network:
        try:
            count = len(ProviderClient(settings).models())
            rows.append((True, "network", f"provider returned {count} models"))
        except ProviderError as error:
            rows.append((False, "network", str(error)))
    for ok, label, value in rows:
        symbol = _color("32", "✓") if ok else _color("33", "!")
        print(f"{symbol} {label:<10} {value}")
    return 0 if all(row[0] for row in rows) else 1


def _config(args: argparse.Namespace) -> int:
    path = config_path()
    if args.action == "path":
        print(path)
    elif args.action == "init":
        print(initialize(path, force=args.force))
    elif args.action == "edit":
        if not path.exists():
            initialize(path)
        editor = os.getenv("VISUAL") or os.getenv("EDITOR") or "vi"
        return subprocess.run([editor, str(path)], check=False).returncode
    else:
        settings = load_settings()
        print(
            f"config             {settings.path}{'' if settings.path.exists() else ' (using defaults)'}"
        )
        print(f"default_profile    {settings.profile}")
        print(f"model              {settings.model}")
        print(f"base_url           {settings.base_url}")
        print(f"api_style          {settings.api_style}")
        print(f"api_key_env        {settings.api_key_env or '(none)'}")
        print(f"credential         {'set' if settings.api_key else 'missing'}")
        print(f"timeout            {settings.timeout:g}")
        print(f"retries            {settings.retries}")
    return 0


def run(argv: Sequence[str] | None = None) -> int:
    values = _normalize_argv(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    if not values:
        parser.print_help()
        return 0
    args = parser.parse_args(values)
    if args.command in {"shell", "ask", "explain"}:
        return _generate(args, args.command)
    if args.command == "models":
        models = ProviderClient(_settings(args)).models()
        if args.match:
            models = [model for model in models if args.match.lower() in model.lower()]
        print("\n".join(models))
        return 0
    if args.command == "doctor":
        return _doctor(args)
    if args.command == "config":
        return _config(args)
    if args.command in {"install", "uninstall"}:
        shell = args.shell or detect_shell()
        action = install if args.command == "install" else uninstall
        asset, target = action(shell, rc=args.rc)
        verb = "installed" if args.command == "install" else "removed"
        print(f"{_color('32', '✓')} Alt+O {verb} for {shell}")
        print(f"  rc:          {target}")
        print(f"  integration: {asset}")
        print("Restart the shell to apply the change.")
        return 0
    raise AssertionError(args.command)


def entrypoint() -> None:
    try:
        raise SystemExit(run())
    except (ConfigError, ProviderError, IntegrationError) as error:
        print(f"{_color('31', 'error:')} {error}", file=sys.stderr)
        if hint := getattr(error, "hint", None):
            print(f"hint: {hint}", file=sys.stderr)
        if os.getenv("CMDSMITH_DEBUG"):
            raise
        raise SystemExit(1)


if __name__ == "__main__":
    entrypoint()
