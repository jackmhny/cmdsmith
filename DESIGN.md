# cmdsmith design

cmdsmith is a new product, not an API-compatible Shell-GPT release.

## Product principles

1. **The shell buffer is the product.** Alt+O should feel native, preserve the
   user's work on failure, and never execute generated text.
2. **Fast by construction.** The runtime is Python's standard library. There is
   no SDK or UI framework import graph to optimize later.
3. **Configuration should explain itself.** TOML profiles, environment
   overrides, `config`, and `doctor` replace import-time prompts and hidden
   mutable state.
4. **Models are provider data.** Model IDs are opaque strings and `models`
   queries the live endpoint. There is no bundled model catalog.
5. **Errors are part of the interface.** Expected failures are concise, avoid
   tracebacks, retain the original shell buffer, and include an actionable hint.
6. **No speculative platform.** No roles, agents, chat store, cache, function
   plugin system, REPL, auto-execution, or compatibility facade exists until a
   demonstrated workflow justifies it.

## Deliberate features

- `cmdsmith <request>` and `cmdsmith shell` forge one editable command.
- `ask` streams concise terminal-oriented answers.
- `explain` highlights command effects, risks, quoting, and portability.
- `models` discovers provider models live.
- Named OpenAI Responses or OpenAI-compatible Chat profiles use XDG TOML.
- `config`, `doctor`, JSON output, clipboard output, retries, and clean errors
  make the command useful in scripts and easy to diagnose.
- Managed Bash/Zsh assets live under the XDG config directory. The rc file gets
  one source stanza, and installation is idempotent and reversible.

## OpenAI protocol choices

Responses is the default API style. Requests are stateless (`store=false`),
separate `instructions` from `input`, and consume typed
`response.output_text.delta` events while streaming. Chat Completions remains a
small alternate wire adapter for local and compatible providers.

## Non-goals

- Executing generated commands.
- Maintaining behavioral compatibility with `sgpt`.
- Shipping model/provider registries.
- Owning conversation history or secrets.
- Hiding provider or network errors behind retries forever.
