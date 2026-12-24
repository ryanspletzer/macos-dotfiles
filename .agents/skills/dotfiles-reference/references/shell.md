# Shell and Prompt

## Shell Configurations

| Shell | Files |
| ----- | ----- |
| **Bash** | `.bash_profile`, `.bashrc` |
| **Zsh** | `.zprofile`, `.zshenv`, `.zshrc` |
| **Fish** | `.config/fish/config.fish`, `conf.d/rustup.fish`, etc. |
| **PowerShell** | `.config/powershell/Microsoft.PowerShell_profile.ps1`, etc. |

All shells share consistent aliases and functions:

- `cls` - clear screen
- `openremote` - open git remote URL in browser
- `syncremote` - sync fork from upstream (handles main/master, optional branch deletion)
- `finder` - open Finder at path
- `claude-box` - run Claude Code for the current repo inside its devcontainer (the `devcontainer` skill's launcher)
- `claudef` / `claudeo` / `claudes` / `claudeh` - run `claude --model` with `fable` / `opus` / `sonnet` / `haiku`
- `textedit` - open file in TextEdit
- `caf` - run `caffeinate -disu` (optional `-s` for screensaver)
- `emacsd` / `ec` / `et` - launch Emacs: standalone GUI, GUI frame on the daemon, terminal frame on the daemon
- `lvim` - launch Neovim (LazyVim); a lone directory argument becomes the working directory, like `code <dir>`
- `code` - launch VS Code with selective extensions
  (reads `.vscode/extensions.json`, disables non-recommended extensions;
  warns if a recommended extension is manually disabled in workspace storage)

## Prompt Theme

**Oh My Posh** with custom theme at `.oh-my-posh/themes/mytheme.yaml`:

- Powerline-style segments
- Shows: user, path, git status, language versions, Azure/AWS context
- Right-aligned: shell name, execution time, clock
- Color-coded git status (yellow for changes, purple for ahead/behind)
