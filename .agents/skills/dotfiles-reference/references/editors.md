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
- **Launch**: `lvim` (`lvim <dir>` opens that directory as the project root)
- **Extras enabled**: `lang.typescript`, `lang.json`, `lang.markdown`,
  `lang.go`, `lang.python`, `lang.dotnet`, `lang.yaml`, `lang.helm`,
  `lang.docker`, `formatting.prettier`, `linting.eslint`,
  `ui.mini-animate`, `coding.mini-surround`, `coding.yanky`,
  `editor.mini-files`, `editor.mini-move`, `editor.inc-rename`,
  `ai.claudecode`
- **Custom plugins**: `tmux.lua` (tmux.nvim), `snacks.lua` (picker nav fix),
  `claudecode.lua` (Claude Code integration),
  `powershell.lua` (PSES LSP + treesitter)
- **Custom plugins (VS Code parity)**: `colorscheme.lua` (vscode.nvim),
  `colorcolumn.lua` (rulers), `multicursor.lua` (multicursor.nvim)
- **Autocmds**: buffer refresh on focus/enter, file change notification,
  trim trailing whitespace on save
- **Options**: rendered whitespace, Shift+arrow selection (`keymodel`)
- **VS Code keys** (`lua/config/keymaps.lua`): modal editing is unchanged;
  each shortcut is bound on Ctrl and again on Cmd (`<D-…>`).
  Cmd reaches Neovim only when the terminal forwards it;
  Ctrl+Shift needs the kitty keyboard protocol (Ghostty, kitty)
  and passes through tmux because of `extended-keys`.
  See the key table below.

## Emacs Configuration

`.config/emacs/` (vanilla Emacs, `use-package` with ELPA and MELPA):

- **Tracked**: `early-init.el`, `init.el`, `update-pses.sh`, `.gitignore`
- **Ignored**: `elpa/`, `tree-sitter/`, `custom.el`, backups, caches
- **Launch**: `emacsd` (standalone GUI) and `ec` (GUI frame on the daemon)
- **Look**: `doom-dark+` theme, doom-modeline, Treemacs sidebar,
  rainbow indent bars, rulers, rendered whitespace, editor tabs (`tab-line`)
- **Tooling**: eglot (LSP), tree-sitter modes, flymake, apheleia
  (format on save), magit, vterm, vertico/consult/corfu completion,
  flyspell (needs `aspell`), `editorconfig-mode`, git-modes
- **Claude Code**: `claude-code-ide` (installed from GitHub with `:vc`);
  `C-c a` opens its menu
- **VS Code keys** (`my/vscode-keys-mode`, section 17.5 of `init.el`):
  a global minor mode that puts the VS Code shortcuts on Cmd (super),
  so the stock Ctrl and Meta bindings all still work.
  Cmd reaches Emacs only in GUI frames.
  `M-x my/vscode-keys-mode` turns the layer off.
- Shift+arrow selects text; window switching is Ctrl+Cmd+arrow.
  Escape cancels like `C-g`.

## VS Code Keys in Neovim and Emacs

The Neovim column lists the Ctrl form; the same key with Cmd is bound too.

| Action | VS Code (macOS) | Neovim | Emacs (GUI) |
| ------ | --------------- | ------ | ----------- |
| Quick Open | Cmd+P | Ctrl+P | Cmd+P |
| Command palette | Cmd+Shift+P | Ctrl+Shift+P, F1 | Cmd+Shift+P |
| Save | Cmd+S | Ctrl+S | Cmd+S |
| Toggle sidebar | Cmd+B | Ctrl+B | Cmd+B |
| Focus explorer | Cmd+Shift+E | Ctrl+Shift+E | Cmd+Shift+E, Cmd+0 |
| Find in files | Cmd+Shift+F | Ctrl+Shift+F | Cmd+Shift+F |
| Replace in files | Cmd+Shift+H | Ctrl+Shift+H | Cmd+Shift+H |
| Symbol in file | Cmd+Shift+O | Ctrl+Shift+O | Cmd+Shift+O |
| Symbol in workspace | Cmd+T | Ctrl+T | Cmd+T |
| Source control | Ctrl+Shift+G | Ctrl+Shift+G | Cmd+Shift+G |
| Problems | Cmd+Shift+M | Ctrl+Shift+M | Cmd+Shift+M |
| Extensions | Cmd+Shift+X | Ctrl+Shift+X | Cmd+Shift+X |
| Toggle terminal | Ctrl+\`, Cmd+J | Ctrl+\`, Cmd+J | Ctrl+\`, Cmd+J |
| Toggle comment | Cmd+/ | Ctrl+/ | Cmd+/ |
| Go to definition | F12 | F12 | F12, Cmd+click |
| Go to references | Shift+F12 | Shift+F12 | Shift+F12 |
| Rename symbol | F2 | F2 | F2 |
| Quick fix | Cmd+. | Ctrl+. | Cmd+. |
| Next/previous problem | F8, Shift+F8 | F8, Shift+F8 | F8, Shift+F8 |
| Move line | Alt+Up/Down | Alt+Up/Down | Alt+Up/Down |
| Copy line | Shift+Alt+Up/Down | Shift+Alt+Up/Down | Shift+Alt+Up/Down |
| Delete line | Cmd+Shift+K | Ctrl+Shift+K | Cmd+Shift+K |
| Insert line below/above | Cmd+Enter, Cmd+Shift+Enter | Ctrl+Enter, Ctrl+Shift+Enter | Cmd+Enter, Cmd+Shift+Enter |
| Indent/outdent line | Cmd+], Cmd+[ | `>>`, `<<` | Cmd+], Cmd+[ |
| Add cursor at next match | Cmd+D | Ctrl+N, Cmd+D | Cmd+D |
| Cursors at all matches | Cmd+Shift+L | Ctrl+Shift+L | Cmd+Shift+L |
| Add cursor above/below | Cmd+Alt+Up/Down | Ctrl+Alt+Up/Down | Cmd+Alt+Up/Down |
| Add cursor at click | Alt+click | Alt+click | Alt+click |
| Next/previous tab | Cmd+Shift+], Cmd+Shift+[ | Ctrl+PageDown/PageUp, Shift+L/H | Cmd+Shift+], Cmd+Shift+[ |
| Close tab | Cmd+W | Cmd+W, `<leader>bd` | Cmd+W |
| Split editor | Cmd+\\ | Cmd+\\, `<leader>\|` | Cmd+\\ |
| Focus editor group | Cmd+1/2/3 | Ctrl+H/J/K/L | Cmd+1/2/3 |
| Settings | Cmd+, | `<leader>fc` | Cmd+, |

Deliberate gaps in Neovim:
Ctrl+D (half-page scroll), Ctrl+W (window prefix), Ctrl+Z, Ctrl+A,
and Ctrl+C/V/X keep their Vim meanings, so those actions exist only on Cmd.

## Editor Coverage Report

`.checks/editor_coverage_report.py` reads a repo's `.vscode/extensions.json`
and reports, per recommended extension,
whether the Neovim, Emacs, and Zed configs have the counterpart: `covered`, `MISSING`, or `not needed`.
An extension its table does not know is reported as `unmapped`.

- Run `make editors` in `~`, or pass repo directories:
  `uv run --script ~/.checks/editor_coverage_report.py ~/git/some-repo`
- Outcome `COVERED` (exit 0) or `GAPS` (exit 2); it only reads files
- Extend `RULES` for a new extension;
  record a deliberate gap, with its reason, in `INTENTIONAL`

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
- **VS Code keys**: `base_keymap` is `VSCode`, so the shortcuts in the key table above
  work in Zed as they do in VS Code; there is no `keymap.json`
- **Extensions**: `auto_install_extensions` is the declarative list
  (themes and icons, C#, Java, PowerShell, HTML, Emmet, Markdown tooling,
  `typos` spell checking, `git-firefly` for gitignore and other git files)
- **Diagnostics**: shown inline at the end of the line (`diagnostics.inline`),
  the counterpart of Error Lens
- **Project-level**: `project_panel.hide_gitignore` and comprehensive
  `file_scan_exclusions` covering non-dot directories, untracked dotfile
  directories, and untracked dotfiles — uses root-relative paths
  (not recursive `**/*` globs) since exclusions apply to the home folder
