# cmdsmith

**Forge commands. Keep control.**

cmdsmith turns a plain-language request into an editable shell command. Its
primary interface is Alt+O: type what you mean, press the shortcut, review the
result in place, then decide whether to run it.

```console
$ cmdsmith "tree this directory but hide Python cache folders"
tree -I '__pycache__'
```

This is a clean replacement for the old Shell-GPT fork—not a compatibility
layer. It has no runtime dependencies, model registry, chat database, role
system, function plugins, cache, REPL, auto-execution, or import-time setup.

## Why it feels different

- One `cmdsmith` command instead of overlapping legacy entry points.
- Standard-library startup with no OpenAI SDK, Typer, Rich, or LiteLLM imports.
- A polished Alt+O spinner that supports Emacs and Zsh vi-insert keymaps.
- The original buffer always returns when the provider fails.
- XDG-native TOML and named provider profiles, with no API key stored by default.
- Live `models`, readable `doctor`, JSON output, clipboard support, and streaming
  answers.
- Concise errors and actionable hints instead of application tracebacks.
- Zero runtime dependencies; the lockfile only pins build/test tooling.

## Install

Python 3.11 or newer is required. From this checkout:

```sh
uv tool install .
cmdsmith install zsh   # or: cmdsmith install bash
exec zsh               # restart your current shell
```

The installer writes the widget to
`${XDG_CONFIG_HOME:-~/.config}/cmdsmith/integration.zsh` and adds one managed
`source` stanza to `$ZDOTDIR/.zshrc` (or `~/.zshrc` when `ZDOTDIR` is unset).
It does not paste the widget implementation into your dotfiles.

Use `--rc` when you want an explicit target:

```sh
cmdsmith install zsh --rc ~/.config/zsh/.zshrc
```

Installation is idempotent. Remove it cleanly with:

```sh
cmdsmith uninstall zsh
```

## Use

The default mode generates a command and never executes it:

```sh
cmdsmith "find files larger than 500 MB"
cmdsmith --model gpt-5.6-terra "show processes listening on TCP ports"
printf '%s' "undo the last local git commit" | cmdsmith shell --stdin
```

Useful companion modes:

```sh
cmdsmith explain "find . -type f -mtime -1 -print0 | xargs -0 ls -lh"
cmdsmith ask "when should I use git restore instead of reset?"
cmdsmith models --match gpt-5.6
cmdsmith doctor --network
```

Script and clipboard ergonomics:

```sh
cmdsmith shell --json "list hidden files"
cmdsmith shell --copy "copy the current path"
```

JSON includes the generated text, effective model, and elapsed milliseconds.
Clipboard mode detects `pbcopy`, `wl-copy`, `xclip`, `xsel`, or Windows `clip`.

## Alt+O

After `cmdsmith install`, type a request directly into Bash or Zsh and press
Alt+O (Escape followed by `o`). The widget:

1. preserves the original buffer;
2. animates a small Braille spinner while the request is running;
3. replaces the buffer only after a nonempty successful response;
4. shows a concise provider error and restores the request on failure;
5. leaves execution entirely to you.

In Zsh, both Emacs mode and `viins` mode are bound explicitly. Some terminal
emulators reserve Alt+O; configure yours to send `Escape o` if necessary.

## Configuration

cmdsmith works without creating a file. It reads:

```text
${XDG_CONFIG_HOME:-~/.config}/cmdsmith/config.toml
```

Create a commented template or open it in `$VISUAL`/`$EDITOR`:

```sh
cmdsmith config init
cmdsmith config edit
cmdsmith config show
```

Example:

```toml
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

[profiles.local]
base_url = "http://127.0.0.1:11434/v1"
api_style = "chat"
api_key_env = ""
model = "my-local-model"
```

Select a profile per shell or invocation:

```sh
export OPENAI_API_KEY='...'
export CMDSMITH_PROFILE=openai

cmdsmith --profile local "show disk usage"
```

Every setting has an environment override:

| Variable | Meaning |
|---|---|
| `CMDSMITH_CONFIG` | Exact TOML path |
| `CMDSMITH_CONFIG_DIR` | XDG-style state directory override |
| `CMDSMITH_PROFILE` | Selected named profile |
| `CMDSMITH_MODEL` | Any provider model ID |
| `CMDSMITH_BASE_URL` | API root, normally ending in `/v1` |
| `CMDSMITH_API_STYLE` | `responses` or `chat` |
| `CMDSMITH_API_KEY` | Direct key override |
| `CMDSMITH_API_KEY_ENV` | Name of the environment variable holding a key |
| `CMDSMITH_TIMEOUT` | Request timeout in seconds |
| `CMDSMITH_RETRIES` | Retries for transient HTTP/network errors |
| `CMDSMITH_REASONING_EFFORT` | Responses reasoning effort |
| `CMDSMITH_MAX_OUTPUT_TOKENS` | Response output ceiling |
| `CMDSMITH_VERBOSITY` | Responses text verbosity |
| `CMDSMITH_SHELL_RC` | Shell installer target override |
| `CMDSMITH_DEBUG` | Show tracebacks for development |

Environment variables override the selected profile, which overrides top-level
TOML, which overrides built-in defaults. API keys are only reported as “set” or
“missing” by `config` and `doctor`.

## Models and providers

Model IDs are opaque strings passed directly to the endpoint. `cmdsmith models`
queries `/v1/models`; there is no stale `models.yml` to update.

OpenAI uses the Responses API by default, following the official
[Responses migration guide](https://developers.openai.com/api/docs/guides/migrate-to-responses)
and [streaming event guide](https://developers.openai.com/api/docs/guides/streaming-responses).
Compatible and local providers can use the small Chat Completions adapter.

The default is `gpt-5.6-luna`, currently described by OpenAI as the fast,
low-cost GPT-5.6 option. Change it at any time through TOML, `CMDSMITH_MODEL`, or
`--model`; cmdsmith itself does not need an update.

## Development

```sh
uv sync --frozen --extra test
uv run --frozen --extra test pytest
uv build
```

The tests exercise real local HTTP endpoints, Responses and Chat payloads,
streaming SSE, arbitrary future model IDs, clean subprocess output, error
redaction, config precedence, live model discovery, idempotent XDG installation,
legacy-widget removal, and Bash/Zsh syntax.

See [DESIGN.md](DESIGN.md) for the deliberately small product boundary.

## License

MIT. The repository began as an experiment around Shell-GPT, but cmdsmith's
runtime and interface are a new implementation.
