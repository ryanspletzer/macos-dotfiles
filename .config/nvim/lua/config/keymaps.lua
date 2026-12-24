-- Keymaps are automatically loaded on the VeryLazy event
-- Default keymaps that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/keymaps.lua

-- VS Code-style keys layered on top of LazyVim (modal editing is untouched).
-- Each shortcut is bound twice: with Ctrl (works in every terminal, and through
-- tmux thanks to extended-keys) and with Cmd (`<D-…>`, which arrives only when
-- the terminal or GUI forwards the Cmd key).
-- Ctrl+Shift combinations need the kitty keyboard protocol (Ghostty, kitty);
-- F1 is the fallback for the command palette.
-- Cheat sheet: the editors reference of the /dotfiles-reference skill.

local map = vim.keymap.set

--- Bind `key` under both the Ctrl and the Cmd modifier.
--- `key` is the part after the modifier, e.g. "p" or "S-p".
local function vsc(modes, key, rhs, desc, opts)
  opts = vim.tbl_extend("force", { desc = desc, silent = true }, opts or {})
  for _, mod in ipairs({ "C", "D" }) do
    map(modes, "<" .. mod .. "-" .. key .. ">", rhs, opts)
  end
end

-- Quick Open, command palette, search ----------------------------------------
vsc("n", "p", function()
  LazyVim.pick("files")()
end, "Quick Open (Root Dir)")

local function palette()
  Snacks.picker.commands()
end
vsc({ "n", "i", "x" }, "S-p", palette, "Command Palette")
map({ "n", "i", "x" }, "<F1>", palette, { desc = "Command Palette" })

vsc("n", "S-f", function()
  LazyVim.pick("live_grep")()
end, "Find in Files")
vsc("n", "S-h", function()
  require("grug-far").open()
end, "Replace in Files")
vsc("n", "S-o", function()
  Snacks.picker.lsp_symbols()
end, "Go to Symbol in File")
vsc("n", "t", function()
  Snacks.picker.lsp_workspace_symbols()
end, "Go to Symbol in Workspace")
map("n", "<D-f>", function()
  Snacks.picker.lines()
end, { desc = "Find in File" })

-- Sidebar and panels ---------------------------------------------------------
local function explorer(action)
  return function()
    require("neo-tree.command").execute(vim.tbl_extend("force", { dir = LazyVim.root() }, action))
  end
end
vsc("n", "b", explorer({ toggle = true }), "Toggle Explorer")
vsc("n", "S-e", explorer({ focus = true }), "Focus Explorer")
vsc("n", "S-g", function()
  Snacks.lazygit({ cwd = LazyVim.root.git() })
end, "Source Control (lazygit)")
vsc("n", "S-m", "<cmd>Trouble diagnostics toggle<cr>", "Problems")
vsc("n", "S-x", "<cmd>Lazy<cr>", "Extensions (lazy.nvim)")

-- Terminal: Ctrl+` as in VS Code; Cmd+J toggles the panel.
-- LazyVim puts the terminal on Ctrl+/, which VS Code uses for comments.
for _, lhs in ipairs({ "<C-/>", "<C-_>" }) do
  pcall(vim.keymap.del, "n", lhs)
  pcall(vim.keymap.del, "t", lhs)
end
local function terminal()
  Snacks.terminal(nil, { cwd = LazyVim.root() })
end
for _, lhs in ipairs({ "<C-`>", "<D-j>" }) do
  map({ "n", "t" }, lhs, terminal, { desc = "Toggle Terminal" })
end

-- Comments: Ctrl+/ (`<C-_>` is what terminals without the kitty protocol send).
for _, lhs in ipairs({ "<C-/>", "<C-_>", "<D-/>" }) do
  map("n", lhs, "gcc", { remap = true, desc = "Toggle Comment" })
  map("x", lhs, "gc", { remap = true, desc = "Toggle Comment" })
  map("i", lhs, "<C-o>gcc", { remap = true, desc = "Toggle Comment" })
end

-- Code navigation and refactoring --------------------------------------------
map("n", "<F12>", vim.lsp.buf.definition, { desc = "Go to Definition" })
for _, lhs in ipairs({ "<S-F12>", "<F24>" }) do -- terminals report Shift+F12 as F24
  map("n", lhs, function()
    Snacks.picker.lsp_references()
  end, { desc = "Go to References" })
end
map("n", "<F2>", function()
  return ":IncRename " .. vim.fn.expand("<cword>")
end, { expr = true, desc = "Rename Symbol" })
vsc({ "n", "x" }, ".", vim.lsp.buf.code_action, "Quick Fix")
map("n", "<F8>", function()
  vim.diagnostic.jump({ count = 1, float = true })
end, { desc = "Next Problem" })
for _, lhs in ipairs({ "<S-F8>", "<F20>" }) do -- terminals report Shift+F8 as F20
  map("n", lhs, function()
    vim.diagnostic.jump({ count = -1, float = true })
  end, { desc = "Previous Problem" })
end

-- Lines: Alt+Up/Down moves, Shift+Alt+Up/Down copies -------------------------
map({ "n", "i", "x" }, "<A-Up>", "<A-k>", { remap = true, desc = "Move Line Up" })
map({ "n", "i", "x" }, "<A-Down>", "<A-j>", { remap = true, desc = "Move Line Down" })
map("n", "<S-A-Down>", "<cmd>copy .<cr>", { desc = "Copy Line Down" })
map("n", "<S-A-Up>", "<cmd>copy .-1<cr>", { desc = "Copy Line Up" })
map("i", "<S-A-Down>", "<cmd>copy .<cr>", { desc = "Copy Line Down" })
map("i", "<S-A-Up>", "<cmd>copy .-1<cr>", { desc = "Copy Line Up" })
map("x", "<S-A-Down>", ":copy '><cr>gv", { silent = true, desc = "Copy Selection Down" })
map("x", "<S-A-Up>", ":copy '<-1<cr>gv", { silent = true, desc = "Copy Selection Up" })
vsc({ "n", "i" }, "S-k", "<cmd>delete<cr>", "Delete Line")
vsc("i", "CR", "<C-o>o", "Insert Line Below")
vsc("i", "S-CR", "<C-o>O", "Insert Line Above")

-- Tabs (buffers) and splits --------------------------------------------------
map("n", "<C-PageDown>", "<cmd>bnext<cr>", { desc = "Next Tab" })
map("n", "<C-PageUp>", "<cmd>bprevious<cr>", { desc = "Previous Tab" })
map("n", "<D-S-]>", "<cmd>bnext<cr>", { desc = "Next Tab" })
map("n", "<D-S-[>", "<cmd>bprevious<cr>", { desc = "Previous Tab" })
map("n", "<D-w>", function()
  Snacks.bufdelete()
end, { desc = "Close Tab" })
map("n", "<D-\\>", "<cmd>vsplit<cr>", { desc = "Split Editor Right" })

-- Cmd-only basics (Ctrl+S save is a LazyVim default; the Ctrl twins of the
-- rest are core Vim keys and stay as they are) -------------------------------
map({ "n", "i", "x", "s" }, "<D-s>", "<cmd>w<cr><esc>", { desc = "Save File" })
map("n", "<D-a>", "ggVG", { desc = "Select All" })
map({ "n", "i" }, "<D-z>", "<cmd>undo<cr>", { desc = "Undo" })
map({ "n", "i" }, "<D-S-z>", "<cmd>redo<cr>", { desc = "Redo" })
map("x", "<D-c>", '"+y', { desc = "Copy" })
map("x", "<D-x>", '"+d', { desc = "Cut" })
map({ "n", "x" }, "<D-v>", '"+p', { desc = "Paste" })
map({ "i", "c" }, "<D-v>", "<C-r>+", { desc = "Paste" })
