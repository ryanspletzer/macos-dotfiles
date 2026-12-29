-- Options are automatically loaded before lazy.nvim startup
-- Default options that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/options.lua

-- Auto-reload files changed outside Neovim
vim.opt.autoread = true

-- System clipboard integration
vim.opt.clipboard = "unnamedplus"

-- Python language server: ty instead of LazyVim's default pyright
vim.g.lazyvim_python_lsp = "ty"

-- Use absolute line numbers (disable LazyVim's default relative numbers)
vim.opt.relativenumber = false

-- VS Code-style editing behaviour ---------------------------------------------
-- Render whitespace (VS Code: editor.renderWhitespace = all)
vim.opt.list = true
vim.opt.listchars = { space = "·", tab = "→ ", trail = "·", nbsp = "␣" }

-- Shift+arrows start a selection; plain arrows end it
vim.opt.keymodel = "startsel,stopsel"

-- Left/right arrows wrap to the previous/next line
vim.opt.whichwrap:append("<,>,[,]")
