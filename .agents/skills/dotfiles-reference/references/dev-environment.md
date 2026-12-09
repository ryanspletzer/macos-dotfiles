# Development Environment

## Language/Runtime Managers

| Tool | Managed By | Notes |
| ---- | ---------- | ----- |
| **Ruby** | chruby | Default: ruby-3.4.1 |
| **Python** | pyenv + pyenv-virtualenv | Auto-activates via direnv |
| **Node.js** | nvm | Via Homebrew |
| **Rust** | rustup | Cargo env sourced in shells |

## Key Tools

- **Homebrew** at `/opt/homebrew`
- **direnv** for per-directory env
- **fzf** for fuzzy finding
- **uv** for Python package/tool management (`uvx` for one-off runs,
  `uv tool install` for persistent CLI tools)

## Zsh Plugins (via Homebrew)

- zsh-syntax-highlighting
- zsh-autocomplete
- zsh-autosuggestions
