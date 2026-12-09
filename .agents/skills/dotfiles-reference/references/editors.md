# Editors and Terminal Tools

## tmux Configuration

`.tmux.conf`:

- **Prefix**: `Ctrl+a` (rebound from `Ctrl+b`)
- **Plugins** (via TPM): `tmux.nvim` (cross-pane nav/resize),
  `tmux-resurrect`, `tmux-continuum`, `tmux-yank`
- Seamless `Ctrl+h/j/k/l` navigation with Neovim via `tmux.nvim`
- Pane resize with `Ctrl+Shift+Arrow` (also crosses Neovim boundary)
- `prefix + C` for 60/40 Claude Code layout split
- 50k scrollback, focus events, clipboard integration, auto-rename

## Neovim/LazyVim Configuration

`.config/nvim/` (LazyVim starter with customizations):

- **Tracked**: `init.lua`, `lua/config/*.lua`, `lua/plugins/*.lua`, `stylua.toml`
- **Ignored**: `lazy-lock.json`, `.neoconf.json`, `lazyvim.json`, `LICENSE`,
  `README.md`, `.gitignore` (auto-generated or starter boilerplate)
- **Extras enabled**: `lang.typescript`, `lang.json`, `lang.markdown`,
  `lang.go`, `lang.python`, `lang.dotnet`, `lang.yaml`, `lang.helm`,
  `lang.docker`, `formatting.prettier`, `linting.eslint`,
  `ui.mini-animate`, `coding.mini-surround`, `coding.yanky`,
  `editor.mini-files`, `editor.mini-move`, `editor.inc-rename`,
  `ai.claudecode`
- **Custom plugins**: `tmux.lua` (tmux.nvim), `snacks.lua` (picker nav fix),
  `claudecode.lua` (Claude Code integration),
  `powershell.lua` (PSES LSP + treesitter)
- **Autocmds**: buffer refresh on focus/enter, file change notification

## Micro Configuration

`.config/micro/` (lightweight terminal editor, VS Code-style keybindings):

- **Tracked**: `settings.json`, `bindings.json`, `README.md`,
  `plug/fzfopen/` (local Ctrl+P fuzzy-open plugin, requires `fzf`)
- **Ignored**: `buffers/`, `backups/`, third-party plugins under `plug/`
- **Third-party plugin** (reinstall on new machines):
  `micro -plugin install filemanager` (Ctrl+B file tree)
- Key overrides: Ctrl+P fuzzy open, Ctrl+B file tree, Ctrl+D multi-cursor,
  Ctrl+/ comment, Ctrl+G go-to-line, F1 help
- Full cheat sheet and rationale in `.config/micro/README.md`

## Helix Configuration

`.config/helix/` (modal terminal editor, Kakoune-style;
VS Code-flavored conveniences on top):

- **Tracked**: `config.toml`, `languages.toml`, `README.md`
- **Ignored**: everything else under `.config/helix/`
  (state lives in `~/.local/state/helix` and `~/.cache/helix` anyway)
- No plugins — pickers, file explorer, LSP, and tree-sitter are built in
- Key overrides: Ctrl+S save, Ctrl+P file picker, Ctrl+B file explorer,
  Ctrl+/ comment; `dark_plus` theme (VS Code Dark+ port);
  per-filetype 2-space indents in `languages.toml` mirror VS Code
- Full cheat sheet and VS Code-to-Helix mapping in `.config/helix/README.md`

## VS Code Settings

`Library/Application Support/Code/User/settings.json`:

- Font: CaskaydiaCove Nerd Font
- Format on save/paste/type enabled
- GPG commit signing
- Language-specific tab sizes (2 spaces for most, 4 for Python)
- AWS CloudFormation YAML schema support
- Rulers at 80, 100, 114, 116, 120

`.vscode/extensions.json`:

- Recommendations for the 12 extensions relevant to this dotfiles repo
  (PowerShell, YAML, Markdown, Prettier, EditorConfig, spell checker,
  GitLens, Git Graph, gitignore syntax, error lens, indent rainbow,
  Claude Code)
- The shell-level `code` function reads this file, disables
  non-recommended extensions automatically, and warns if a recommended
  extension has been manually disabled in VS Code workspace storage

## Zed Settings

Global settings at `.config/zed/settings.json`,
project-level settings at `.zed/settings.json`:

- **Global**: theme, fonts, editor behavior, language overrides
  (mirrors VS Code settings where possible)
- **Project-level**: `project_panel.hide_gitignore` and comprehensive
  `file_scan_exclusions` covering non-dot directories, untracked dotfile
  directories, and untracked dotfiles — uses root-relative paths
  (not recursive `**/*` globs) since exclusions apply to the home folder
