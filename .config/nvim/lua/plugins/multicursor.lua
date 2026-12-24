-- Multiple cursors, VS Code style.
-- Ctrl+N / Cmd+D adds a cursor at the next match of the word or selection
-- (Ctrl+D stays Vim's half-page scroll), Cmd+Shift+L selects every match,
-- Ctrl+Alt+Up/Down (or Cmd+Alt+Up/Down) adds a cursor above/below,
-- Alt+click adds a cursor at the mouse, Esc collapses back to one cursor.
return {
  {
    "jake-stewart/multicursor.nvim",
    branch = "1.0",
    event = "VeryLazy",
    config = function()
      local mc = require("multicursor-nvim")
      mc.setup()

      local set = vim.keymap.set
      for _, lhs in ipairs({ "<C-n>", "<D-d>" }) do
        set({ "n", "x" }, lhs, function()
          mc.matchAddCursor(1)
        end, { desc = "Add Cursor at Next Match" })
      end
      for _, lhs in ipairs({ "<C-S-l>", "<D-S-l>" }) do
        set({ "n", "x" }, lhs, mc.matchAllAddCursors, { desc = "Add Cursors at All Matches" })
      end
      for _, mod in ipairs({ "C-A", "D-A" }) do
        set({ "n", "x" }, "<" .. mod .. "-Up>", function()
          mc.lineAddCursor(-1)
        end, { desc = "Add Cursor Above" })
        set({ "n", "x" }, "<" .. mod .. "-Down>", function()
          mc.lineAddCursor(1)
        end, { desc = "Add Cursor Below" })
      end
      set("n", "<A-LeftMouse>", mc.handleMouse, { desc = "Add Cursor at Click" })
      set("n", "<A-LeftDrag>", mc.handleMouseDrag)
      set("n", "<A-LeftRelease>", mc.handleMouseRelease)

      -- These apply only while there is more than one cursor.
      mc.addKeymapLayer(function(layerSet)
        layerSet({ "n", "x" }, "<C-k>", function()
          mc.matchSkipCursor(1)
        end)
        layerSet("n", "<Esc>", function()
          if not mc.cursorsEnabled() then
            mc.enableCursors()
          else
            mc.clearCursors()
          end
        end)
      end)
    end,
  },
}
