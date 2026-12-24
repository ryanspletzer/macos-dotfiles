;;; init.el --- Main configuration  -*- lexical-binding: t; -*-

;;; Commentary:
;; Vanilla Emacs 30+ config using built-ins where possible, MELPA otherwise.

;;; Code:

;; =========================================================================
;; 1. Package bootstrap
;; =========================================================================
(require 'use-package)
(setq use-package-always-ensure t)

;; Add MELPA for packages not available on GNU/NonGNU ELPA.
(add-to-list 'package-archives '("melpa" . "https://melpa.org/packages/") t)

;; Refresh archives on first launch (when elpa/ doesn't exist yet).
(unless (file-exists-p (expand-file-name "elpa" user-emacs-directory))
  (package-refresh-contents))

;; =========================================================================
;; 2. System / PATH
;; =========================================================================
;; Pull PATH from the login shell so Homebrew, pyenv, nvm, cargo, etc.
;; are available inside Emacs (especially GUI launches).
(use-package exec-path-from-shell
  :config
  (dolist (var '("PATH" "MANPATH" "GOPATH" "PYENV_ROOT" "NVM_DIR"
                 "CARGO_HOME" "GPG_TTY"))
    (add-to-list 'exec-path-from-shell-variables var))
  (exec-path-from-shell-initialize))

;; ~/.cargo/bin holds cargo-installed tools (e.g. emacs-lsp-booster) and is not
;; on the login-shell PATH. Add it here, early, so later `executable-find'
;; guards (e.g. eglot-booster) can see those binaries.
(add-to-list 'exec-path (expand-file-name "~/.cargo/bin"))

;; =========================================================================
;; 3. Core editor
;; =========================================================================
;; Encoding
(set-language-environment "UTF-8")
(prefer-coding-system 'utf-8)

;; Clipboard integration
(setq select-enable-clipboard t
      select-enable-primary t)

;; Line numbers (absolute)
(global-display-line-numbers-mode 1)

;; Show column number in modeline (next to line number)
(column-number-mode 1)

;; Auto-revert files changed on disk
(global-auto-revert-mode 1)
(setq global-auto-revert-non-file-buffers t)

;; Indentation defaults (2 spaces, no tabs)
(setq-default indent-tabs-mode nil
              tab-width 2)

;; Auto-close pairs
(electric-pair-mode 1)

;; Honour a project's .editorconfig (built in; off by default)
(editorconfig-mode 1)

;; Trim trailing whitespace on save
(add-hook 'before-save-hook #'delete-trailing-whitespace)

;; Whitespace visualization (spaces/tabs in prog-mode)
(setq whitespace-style '(face tabs spaces trailing
                          space-mark tab-mark)
      whitespace-display-mappings
      '((space-mark   ?\  [?\xB7]  [?.])
        (tab-mark     ?\t [?\xBB ?\t] [?\\ ?\t])))
(add-hook 'prog-mode-hook #'whitespace-mode)

;; Ensure final newline
(setq require-final-newline t)

;; Backups in a single directory
(setq backup-directory-alist
      `(("." . ,(expand-file-name "backups" user-emacs-directory))))
(setq make-backup-files t
      backup-by-copying t
      delete-old-versions t
      kept-new-versions 6
      kept-old-versions 2
      version-control t)

;; Smoother scrolling
(setq scroll-conservatively 101
      scroll-margin 3)

;; Short yes/no prompts
(setq use-short-answers t)

;; =========================================================================
;; 4. UI / appearance
;; =========================================================================
;; Font (GUI only)
(defun my/setup-fonts ()
  "Apply the GUI fonts when the selected frame is graphical."
  (when (display-graphic-p)
    (set-face-attribute 'default nil
                        :family "CaskaydiaCove Nerd Font"
                        :height 120)
    ;; Use Symbols Nerd Font Mono for icon glyphs to prevent clipping.
    (dolist (range '((#xe000 . #xf8ff)    ; Private Use Area
                     (#xf0000 . #xfffff)  ; Supplementary PUA-A
                     (#x100000 . #x10ffff))) ; Supplementary PUA-B
      (set-fontset-font t range "Symbols Nerd Font Mono"))))

;; A daemon has no display while init.el runs, so fonts are applied when a
;; client frame is created (`ec'); a standalone Emacs applies them right away.
(if (daemonp)
    (add-hook 'server-after-make-frame-hook #'my/setup-fonts)
  (my/setup-fonts))

;; Theme
(use-package doom-themes
  :config
  (load-theme 'doom-dark+ t)
  (doom-themes-org-config))

;; Modeline
(use-package doom-modeline
  :init (doom-modeline-mode 1)
  :config
  (setq doom-modeline-height 28
        doom-modeline-bar-width 4))

;; Icons for modeline (run M-x nerd-icons-install-fonts on first launch)
(use-package nerd-icons)

;; Column ruler at 120 (primary wrap limit — full-height line)
(setq-default display-fill-column-indicator-column 120)
(global-display-fill-column-indicator-mode 1)

;; Additional column markers at 80, 100, 114, 116 (highlight character at column)
(defface my-column-marker '((t (:background "gray25")))
  "Face for secondary column markers.")

(defun my-column-markers ()
  "Highlight the character at columns 80, 100, 114, and 116."
  (font-lock-add-keywords
   nil
   '(("^.\\{79\\}\\(.\\)" 1 'my-column-marker prepend)
     ("^.\\{99\\}\\(.\\)" 1 'my-column-marker prepend)
     ("^.\\{113\\}\\(.\\)" 1 'my-column-marker prepend)
     ("^.\\{115\\}\\(.\\)" 1 'my-column-marker prepend))))

(add-hook 'prog-mode-hook #'my-column-markers)

;; Highlight current line
(global-hl-line-mode 1)

;; Bracket colorization
(use-package rainbow-delimiters
  :hook (prog-mode . rainbow-delimiters-mode))

;; Indent guides (vertical bars with rainbow colors, like VS Code)
(use-package indent-bars
  :custom
  (indent-bars-color '(highlight :face-bg t :blend 0.3))
  (indent-bars-color-by-depth
   '(:palette ("dodger blue" "hot pink" "green yellow" "orange"
               "medium orchid" "cyan" "yellow green" "sandy brown")
     :blend 1.0))
  (indent-bars-highlight-current-depth '(:blend 1.0 :width 0.25))
  (indent-bars-prefer-character t)
  (indent-bars-treesit-support t)
  (indent-bars-no-descend-string t)
  (indent-bars-treesit-ignore-blank-lines-types '("module"))
  :hook ((prog-mode . indent-bars-mode)
         (yaml-ts-mode . indent-bars-mode)))

;; =========================================================================
;; 5. Completion (minibuffer)
;; =========================================================================
;; Vertical completion UI
(use-package vertico
  :init (vertico-mode 1))

;; Flexible matching
(use-package orderless
  :custom
  (completion-styles '(orderless basic))
  (completion-category-overrides '((file (styles basic partial-completion)))))

;; Rich annotations in minibuffer
(use-package marginalia
  :init (marginalia-mode 1))

;; Search and navigation commands
(use-package consult
  :bind (("C-x b"   . consult-buffer)
         ("C-x 4 b" . consult-buffer-other-window)
         ("M-g g"   . consult-goto-line)
         ("M-g M-g" . consult-goto-line)
         ("M-s l"   . consult-line)
         ("M-s r"   . consult-ripgrep)
         ("M-s f"   . consult-find)))

;; Editable grep results (multi-file search-and-replace)
(use-package wgrep)

;; =========================================================================
;; 6. In-buffer completion
;; =========================================================================
(use-package corfu
  :custom
  (corfu-auto t)
  (corfu-auto-delay 0.2)
  (corfu-auto-prefix 2)
  :init (global-corfu-mode 1))

(use-package cape
  :init
  (add-hook 'completion-at-point-functions #'cape-dabbrev)
  (add-hook 'completion-at-point-functions #'cape-file)
  (add-hook 'completion-at-point-functions #'cape-keyword))

;; =========================================================================
;; 7. Snippets
;; =========================================================================
(use-package yasnippet
  :config (yas-global-mode 1))

(use-package yasnippet-snippets)

;; =========================================================================
;; 7.5. Surround editing
;; =========================================================================
(use-package embrace
  :bind ("C-c s" . embrace-commander))

;; Multi-cursor inline editing (edit all occurrences simultaneously)
(use-package iedit
  :bind ("C-;" . iedit-mode))

;; =========================================================================
;; 8. LSP (eglot — built-in)
;; =========================================================================
;; Server installation — Homebrew for everything with a formula, so updates
;; are a single `brew upgrade`:
;;   brew install \
;;     typescript-language-server bash-language-server yaml-language-server \
;;     vscode-langservers-extracted dockerfile-language-server prettier \
;;     gopls ruby-lsp ty lua-language-server taplo marksman \
;;     rust-analyzer
;;   ruff / markdownlint-cli2 / yamllint / shellcheck: already installed.
;;   C#:          dotnet tool install -g csharp-ls   (no brew formula; ~/.dotnet/tools)
;;   PowerShell:  run ~/.config/emacs/update-pses.sh (PSES from GitHub release;
;;                bundles PSScriptAnalyzer for lint diagnostics)

;; PowerShell Editor Services launcher (installed by update-pses.sh).
;; PSES is not a plain stdio binary; it bootstraps via Start-EditorServices.ps1.
(defun my/eglot-pses-contact (_interactive &rest _)
  "Return the command eglot uses to launch PSES over stdio."
  (let* ((bundle (expand-file-name "powershell-editor-services"
                                   user-emacs-directory))
         (start  (expand-file-name
                  "PowerShellEditorServices/Start-EditorServices.ps1" bundle))
         (session (make-temp-file "pses-session" nil ".json"))
         (log    (expand-file-name "pses.log" temporary-file-directory)))
    (list "pwsh" "-NoLogo" "-NoProfile" "-File" start
          "-HostName" "Emacs" "-HostProfileId" "Emacs" "-HostVersion" "1.0.0"
          "-BundledModulesPath" bundle
          "-SessionDetailsPath" session
          "-LogPath" log "-LogLevel" "Normal"
          "-Stdio")))

(use-package eglot
  :ensure nil  ; built-in
  :hook ((typescript-ts-mode . eglot-ensure)
         (tsx-ts-mode        . eglot-ensure)
         (js-ts-mode         . eglot-ensure)
         (go-ts-mode         . eglot-ensure)
         (python-ts-mode     . eglot-ensure)
         (bash-ts-mode       . eglot-ensure)
         (sh-mode            . eglot-ensure)
         (yaml-ts-mode       . eglot-ensure)
         (json-ts-mode       . eglot-ensure)
         (lua-ts-mode        . eglot-ensure)
         (ruby-ts-mode       . eglot-ensure)
         (rust-ts-mode       . eglot-ensure)
         (csharp-ts-mode     . eglot-ensure)
         (dockerfile-ts-mode . eglot-ensure)
         (toml-ts-mode       . eglot-ensure)
         (markdown-mode      . eglot-ensure)
         (powershell-mode    . eglot-ensure))
  :config
  ;; Prefer ty + ruby-lsp over eglot's older defaults, and register
  ;; servers eglot doesn't ship out of the box (taplo, marksman, PSES).
  (add-to-list 'eglot-server-programs
               '(python-ts-mode "ty" "server"))
  (add-to-list 'eglot-server-programs
               '(ruby-ts-mode "ruby-lsp"))
  (add-to-list 'eglot-server-programs
               '(toml-ts-mode "taplo" "lsp" "stdio"))
  (add-to-list 'eglot-server-programs
               '(markdown-mode "marksman"))
  (add-to-list 'eglot-server-programs
               (cons 'powershell-mode #'my/eglot-pses-contact))
  ;; YAML: enable SchemaStore so GitHub Actions, Ansible, compose, markdownlint
  ;; configs, etc. get schema validation + completion automatically. Other
  ;; servers ignore the :yaml section.
  (setq-default eglot-workspace-configuration
                '(:yaml (:schemaStore (:enable t) :validate t :completion t))))

;; =========================================================================
;; 9. Tree-sitter
;; =========================================================================
;; Auto-install grammars and remap to tree-sitter modes.
;; Run M-x treesit-auto-install-all on first launch.
(use-package treesit-auto
  :custom (treesit-auto-install 'prompt)
  :config
  (treesit-auto-add-to-auto-mode-alist 'all)
  (global-treesit-auto-mode 1))

;; =========================================================================
;; 10. Syntax checking (flymake — built-in)
;; =========================================================================
(use-package flymake
  :ensure nil
  :hook (prog-mode . flymake-mode)
  ;; Show the most severe diagnostic at the end of its line (like Error Lens).
  :custom (flymake-show-diagnostics-at-end-of-line 'short)
  :bind (:map flymake-mode-map
              ("M-n" . flymake-goto-next-error)
              ("M-p" . flymake-goto-prev-error)))

;; Spell checking (flyspell, built in): whole buffer in prose modes, comments
;; and strings only in code. Needs the aspell binary (brew install aspell);
;; without it this block is skipped.
(use-package flyspell
  :ensure nil
  :if (executable-find "aspell")
  :hook ((text-mode . flyspell-mode)
         (prog-mode . flyspell-prog-mode))
  :custom
  (ispell-program-name "aspell")
  (flyspell-issue-message-flag nil)
  :config
  ;; Keep C-; for iedit and C-. free; correct a word with C-M-i or mouse-2.
  (define-key flyspell-mode-map (kbd "C-;") nil)
  (define-key flyspell-mode-map (kbd "C-.") nil))

;; =========================================================================
;; 11. Git
;; =========================================================================
(use-package magit
  :bind ("C-x g" . magit-status)
  :config
  ;; Point to Homebrew GPG for commit signing.
  (setq magit-gpg-executable "/opt/homebrew/bin/gpg"))

;; Major modes for .gitignore, .gitattributes, and git config files
(use-package git-modes)

;; Git gutter (fringe indicators)
(use-package diff-hl
  :hook ((magit-pre-refresh  . diff-hl-magit-pre-refresh)
         (magit-post-refresh . diff-hl-magit-post-refresh))
  :init (global-diff-hl-mode 1))

;; Inline git blame (toggle with C-c b)
(use-package blamer
  :custom
  (blamer-idle-time 0.5)
  (blamer-min-offset 40)
  :bind ("C-c b" . blamer-mode))

;; =========================================================================
;; 12. File navigation
;; =========================================================================
;; Dired — show dotfiles
(setq dired-listing-switches "-alh")

;; project.el — add magit to project menu
(with-eval-after-load 'project
  (define-key project-prefix-map "m" #'magit-project-status)
  (add-to-list 'project-switch-commands '(magit-project-status "Magit") t))

;; Sidebar file tree (like VS Code explorer / neo-tree)
(use-package treemacs
  :preface
  (defun my/treemacs-show-project ()
    "Display Treemacs for the current buffer's project without stealing focus.
Used on both standalone startup and emacsclient frame creation so the
tree appears for `ec' frames the same way it does for `emacsd'."
    (save-selected-window
      (ignore-errors (treemacs-add-and-display-current-project-exclusively))))
  :bind ("C-c f" . treemacs)
  :hook ((emacs-startup           . my/treemacs-show-project)
         (server-after-make-frame . my/treemacs-show-project))
  :custom
  (treemacs-width 35)
  (treemacs-follow-mode t)
  (treemacs-filewatch-mode t)
  (treemacs-git-mode 'deferred)
  :config
  ;; Make the tree automatically follow the current buffer's project, so it
  ;; re-roots itself as you move between repos — no matter how Emacs was
  ;; launched (Finder/Spotlight, terminal, or emacsclient frame).
  (treemacs-project-follow-mode 1)
  ;; Resize SVG icons to fit line height (font height 120 ≈ 16px).
  ;; GUI-only; the nerd-icons theme below uses font glyphs instead.
  (treemacs-resize-icons 15))

;; Nerd Font glyph icons for Treemacs — renders in BOTH GUI and terminal
;; (Ghostty uses CaskaydiaCove Nerd Font). Replaces the all-the-icons-based
;; doom-colors theme, which only worked in GUI.
(use-package treemacs-nerd-icons
  :after (treemacs nerd-icons)
  :config
  (treemacs-load-theme "nerd-icons"))


;; =========================================================================
;; 13. Formatting (apheleia — async format-on-save)
;; =========================================================================
(use-package apheleia
  :config
  (apheleia-global-mode 1)
  ;; Python: ruff for import-sort + format (black/isort are not installed).
  (setf (alist-get 'python-ts-mode apheleia-mode-alist) '(ruff-isort ruff))
  ;; Disable for modes without a reliable formatter, or where formatting would
  ;; fight our conventions. Markdown is linted/fixed via markdownlint-cli2
  ;; instead (prettier would reflow prose and break semantic line breaks).
  (dolist (mode '(css-mode css-ts-mode scss-mode powershell-mode
                  markdown-mode gfm-mode))
    (setf (alist-get mode apheleia-mode-alist) nil)))

;; =========================================================================
;; 14. Undo
;; =========================================================================
(use-package vundo
  :bind ("C-x u" . vundo))

;; =========================================================================
;; 15. Which-key (built-in in Emacs 30)
;; =========================================================================
(use-package which-key
  :ensure nil
  :config
  (setq which-key-idle-delay 0.5)
  (which-key-mode 1))

;; =========================================================================
;; 16. Language-specific
;; =========================================================================
;; Python — 4-space indent
(add-hook 'python-ts-mode-hook
          (lambda ()
            (setq-local tab-width 4
                        python-indent-offset 4)))

;; Go — tabs (go fmt default)
(add-hook 'go-ts-mode-hook
          (lambda ()
            (setq-local indent-tabs-mode t
                        tab-width 4)))

;; PowerShell — 4-space indent
(use-package powershell
  :mode ("\\.ps[dm]?1\\'" . powershell-mode)
  :hook (powershell-mode . (lambda ()
                             (setq-local tab-width 4
                                         indent-tabs-mode nil))))

;; Fish shell
(use-package fish-mode)

;; Dockerfile
(use-package dockerfile-mode)

;; TOML (pyproject.toml, etc.) — ensure the tree-sitter mode is used so the
;; taplo eglot hook fires.
(add-to-list 'auto-mode-alist '("\\.toml\\'" . toml-ts-mode))

;; YAML stylistic linting (yamllint) layered on the schema validation the LSP
;; already provides.
(use-package flymake-yamllint
  :hook (yaml-ts-mode . flymake-yamllint-setup))

;; Markdown
(use-package markdown-mode
  :mode ("\\.md\\'" . markdown-mode)
  :hook ((markdown-mode . visual-line-mode)
         (markdown-mode . flymake-mode)))

;; Live markdownlint diagnostics (reads the project's .markdownlint.yaml via the
;; `markdownlint' CLI). markdownlint-cli2 stays canonical for save/CI; this is
;; editor-only feedback. C-c C-l runs `markdownlint-cli2 --fix' on the file.
(use-package flymake-markdownlint
  :hook (markdown-mode . flymake-markdownlint-setup))

(defun my/markdownlint-fix ()
  "Run `markdownlint-cli2 --fix' on the current file, then revert the buffer."
  (interactive)
  (unless (and buffer-file-name (derived-mode-p 'markdown-mode))
    (user-error "Not visiting a Markdown file"))
  (save-buffer)
  (call-process "markdownlint-cli2" nil nil nil "--fix" buffer-file-name)
  (revert-buffer :ignore-auto :noconfirm))

(with-eval-after-load 'markdown-mode
  (define-key markdown-mode-map (kbd "C-c C-l") #'my/markdownlint-fix))

;; Org — disable line numbers
(add-hook 'org-mode-hook (lambda () (display-line-numbers-mode -1)))

;; =========================================================================
;; 16.5. Terminal emulator
;; =========================================================================
(use-package vterm
  :bind ("C-c v" . vterm)
  :custom
  (vterm-max-scrollback 10000)
  (vterm-always-compile-module t))

;; =========================================================================
;; 16.7. Tree-sitter power tools & LSP performance
;; =========================================================================
;; Structural navigation/editing driven by tree-sitter (move by syntax node,
;; drag/swap nodes, expand selection by AST). Prefix: C-c o.
(use-package combobulate
  :vc (:url "https://github.com/mickeynp/combobulate" :rev :newest)
  :custom (combobulate-key-prefix "C-c o")
  :hook ((python-ts-mode     . combobulate-mode)
         (js-ts-mode         . combobulate-mode)
         (typescript-ts-mode . combobulate-mode)
         (tsx-ts-mode        . combobulate-mode)
         (json-ts-mode       . combobulate-mode)
         (yaml-ts-mode       . combobulate-mode)
         (go-ts-mode         . combobulate-mode)
         (css-ts-mode        . combobulate-mode)))

;; Code folding via tree-sitter nodes (only activates where a parser exists).
(use-package treesit-fold
  :init (global-treesit-fold-mode 1))

;; Speed up eglot by proxying LSP JSON through emacs-lsp-booster. The
;; `eglot-booster-mode' call is guarded, so this no-ops cleanly until the
;; binary is on PATH. Binary options:
;;   - prebuilt x86_64 release (runs via Rosetta), or
;;   - native build: rustup default stable && cargo install emacs-lsp-booster
(use-package eglot-booster
  :vc (:url "https://github.com/jdtsmith/eglot-booster" :rev :newest)
  :after eglot
  :config
  (when (executable-find "emacs-lsp-booster")
    (eglot-booster-mode)))

;; =========================================================================
;; 16.8. Claude Code
;; =========================================================================
;; IDE integration for the Claude Code CLI, the counterpart of the VS Code
;; extension and claudecode.nvim: Claude sees the active file and selection,
;; and proposed edits open as ediff sessions. The CLI runs in a vterm window.
;; C-c a opens the menu (start, resume, send selection, and so on).
(use-package claude-code-ide
  :vc (:url "https://github.com/manzaltu/claude-code-ide.el" :rev :newest)
  :bind ("C-c a" . claude-code-ide-menu)
  :config
  ;; Expose Emacs tools (xref, imenu, project info) to Claude over MCP.
  (claude-code-ide-emacs-tools-setup))

;; =========================================================================
;; 17. Keybindings / window management
;; =========================================================================
;; Ctrl+Cmd+arrow for Emacs-internal window switching. Shift+arrow is left
;; free so it selects text, as in VS Code.
(windmove-default-keybindings '(control super))

;; tmux integration
(use-package emamux
  :bind (("C-c t r" . emamux:run-command)
         ("C-c t s" . emamux:send-command)
         ("C-c t c" . emamux:close-runner-pane)
         ("C-c t l" . emamux:run-last-command)))

;; ibuffer (better buffer list) at C-x C-b
(global-set-key (kbd "C-x C-b") #'ibuffer)

;; =========================================================================
;; 17.5. VS Code-style behaviour and keys
;; =========================================================================
;; The Cmd (super) key carries the VS Code shortcuts, so every stock Emacs
;; binding on Ctrl and Meta keeps working. Cmd reaches Emacs only in GUI
;; frames (emacsd / ec); in a terminal frame the F-key and Alt bindings still
;; work. Stock Emacs.app already provides Cmd+S/Z/X/C/V/A/F/G/Q.
;; Cheat sheet: the editors reference of the /dotfiles-reference skill.

;; Typing or pasting replaces the selection.
(delete-selection-mode 1)

;; Right-click opens a context menu.
(context-menu-mode 1)

;; Smooth trackpad scrolling.
(pixel-scroll-precision-mode 1)

;; Escape cancels like C-g (GUI frames only; a terminal sends ESC as Meta).
(define-key key-translation-map (kbd "<escape>") (kbd "C-g"))

;; Editor tabs along the top of each window.
(global-tab-line-mode 1)
(dolist (mode '(treemacs-mode vterm-mode))
  (add-to-list 'tab-line-exclude-modes mode))

;; Multiple cursors (Cmd+D, Cmd+Shift+L, Cmd+Alt+Up/Down, Alt+click).
(use-package multiple-cursors)

;; Move the current line or selection up/down (Alt+Up/Down).
(use-package move-text)

(defvar duplicate-line-final-position)
(defvar duplicate-region-final-position)

(defun my/vscode-quick-open ()
  "Open a file by name: project files inside a project, any file otherwise."
  (interactive)
  (if (project-current)
      (project-find-file)
    (call-interactively #'find-file)))

(defun my/vscode-toggle-comment ()
  "Toggle comments on the current line or every line the region touches.
Point and the selection stay where they are."
  (interactive)
  (if (use-region-p)
      (let ((beg (save-excursion (goto-char (region-beginning))
                                 (line-beginning-position)))
            (end (save-excursion (goto-char (region-end))
                                 (if (bolp) (point) (line-end-position)))))
        (comment-or-uncomment-region beg end)
        (setq deactivate-mark nil))
    (save-excursion
      (comment-or-uncomment-region (line-beginning-position)
                                   (line-end-position)))))

(defun my/vscode-copy-line-down ()
  "Duplicate the current line or region below and move to the copy."
  (interactive)
  (let ((duplicate-line-final-position 1)
        (duplicate-region-final-position 1))
    (duplicate-dwim)))

(defun my/vscode-copy-line-up ()
  "Duplicate the current line or region and stay on the upper copy."
  (interactive)
  (let ((duplicate-line-final-position 0)
        (duplicate-region-final-position 0))
    (duplicate-dwim)))

(defun my/vscode-insert-line-below ()
  "Open a new indented line below the current one."
  (interactive)
  (end-of-line)
  (newline-and-indent))

(defun my/vscode-insert-line-above ()
  "Open a new indented line above the current one."
  (interactive)
  (beginning-of-line)
  (newline)
  (forward-line -1)
  (indent-according-to-mode))

(defun my/vscode-shift-lines (columns)
  "Shift the current line, or the lines of the region, by COLUMNS."
  (let ((beg (if (use-region-p)
                 (save-excursion (goto-char (region-beginning))
                                 (line-beginning-position))
               (line-beginning-position)))
        (end (if (use-region-p) (region-end) (line-end-position))))
    (indent-rigidly beg end columns)
    (setq deactivate-mark nil)))

(defun my/vscode-indent-line ()
  "Indent the current line or region by one level."
  (interactive)
  (my/vscode-shift-lines tab-width))

(defun my/vscode-outdent-line ()
  "Outdent the current line or region by one level."
  (interactive)
  (my/vscode-shift-lines (- tab-width)))

(defun my/vscode-delete-to-line-start ()
  "Delete from point back to the beginning of the line."
  (interactive)
  (kill-line 0))

(defun my/vscode-toggle-terminal ()
  "Toggle a vterm panel at the bottom of the frame.
A new terminal starts in the project root."
  (interactive)
  (let* ((buf (get-buffer "*vterm*"))
         (win (and buf (get-buffer-window buf))))
    (cond
     ((and win (eq win (selected-window))) (delete-window win))
     (win (select-window win))
     (t
      (unless buf
        (let ((default-directory (if-let* ((project (project-current)))
                                     (project-root project)
                                   default-directory)))
          (setq buf (save-window-excursion (vterm) (current-buffer)))))
      (select-window
       (display-buffer buf '((display-buffer-at-bottom)
                             (window-height . 0.3))))))))

(defun my/vscode-focus-group (n)
  "Select the Nth editor window, counting from 1 and skipping sidebars."
  (let ((windows (seq-remove (lambda (w) (window-parameter w 'window-side))
                             (window-list nil 'nomini (frame-first-window)))))
    (when-let* ((window (nth (1- n) windows)))
      (select-window window))))

(defun my/vscode-open-settings ()
  "Open the Emacs init file."
  (interactive)
  (find-file user-init-file))

(defvar-keymap my/vscode-keys-mode-map
  :doc "VS Code shortcuts; see `my/vscode-keys-mode'."
  ;; Quick Open, command palette, search
  "s-p"   #'my/vscode-quick-open
  "s-P"   #'execute-extended-command
  "s-F"   #'consult-ripgrep
  "s-H"   #'project-query-replace-regexp
  "M-s-f" #'query-replace
  "s-O"   #'consult-imenu
  "s-t"   #'xref-find-apropos
  ;; Sidebar and panels
  "s-b"   #'treemacs
  "s-E"   #'treemacs-select-window
  "s-0"   #'treemacs-select-window
  "s-G"   #'magit-status
  "s-M"   #'flymake-show-buffer-diagnostics
  "s-X"   #'list-packages
  "s-j"   #'my/vscode-toggle-terminal
  "C-`"   #'my/vscode-toggle-terminal
  "s-,"   #'my/vscode-open-settings
  ;; Code navigation and refactoring
  "<f12>"       #'xref-find-definitions
  "S-<f12>"     #'xref-find-references
  "s-<mouse-1>" #'xref-find-definitions-at-mouse
  "<f2>"        #'eglot-rename
  "s-."         #'eglot-code-actions
  "<f8>"        #'flymake-goto-next-error
  "S-<f8>"      #'flymake-goto-prev-error
  ;; Lines
  "s-/"            #'my/vscode-toggle-comment
  "M-<up>"         #'move-text-up
  "M-<down>"       #'move-text-down
  "M-S-<up>"       #'my/vscode-copy-line-up
  "M-S-<down>"     #'my/vscode-copy-line-down
  "s-K"            #'kill-whole-line
  "s-<return>"     #'my/vscode-insert-line-below
  "S-s-<return>"   #'my/vscode-insert-line-above
  "s-]"            #'my/vscode-indent-line
  "s-["            #'my/vscode-outdent-line
  "s-<backspace>"  #'my/vscode-delete-to-line-start
  "s-<up>"         #'beginning-of-buffer
  "s-<down>"       #'end-of-buffer
  "s-Z"            #'undo-redo
  ;; Multiple cursors
  "s-d"              #'mc/mark-next-like-this-word
  "s-L"              #'mc/mark-all-dwim
  "M-s-<up>"         #'mc/mark-previous-like-this
  "M-s-<down>"       #'mc/mark-next-like-this
  "M-<down-mouse-1>" #'ignore
  "M-<mouse-1>"      #'mc/add-cursor-on-click
  ;; Tabs and editor groups
  "s-w"         #'kill-current-buffer
  "s-}"         #'tab-line-switch-to-next-tab
  "s-{"         #'tab-line-switch-to-prev-tab
  "M-s-<right>" #'tab-line-switch-to-next-tab
  "M-s-<left>"  #'tab-line-switch-to-prev-tab
  "s-\\"        #'split-window-right
  "s-1" (lambda () (interactive) (my/vscode-focus-group 1))
  "s-2" (lambda () (interactive) (my/vscode-focus-group 2))
  "s-3" (lambda () (interactive) (my/vscode-focus-group 3)))

(define-minor-mode my/vscode-keys-mode
  "Global VS Code-style shortcuts on the Cmd key.
Turn the mode off to get the stock bindings back."
  :global t
  :keymap my/vscode-keys-mode-map)

(my/vscode-keys-mode 1)

;; =========================================================================
;; 18. Finalization
;; =========================================================================
;; Load custom.el if it exists.
(when (file-exists-p custom-file)
  (load custom-file 'noerror 'nomessage))

;; Ensure Homebrew is on exec-path (belt-and-suspenders).
(add-to-list 'exec-path "/opt/homebrew/bin")

;; Startup timing
(add-hook 'emacs-startup-hook
          (lambda ()
            (message "Emacs ready in %.2f seconds with %d garbage collections."
                     (float-time (time-subtract after-init-time before-init-time))
                     gcs-done)))

;;; init.el ends here
