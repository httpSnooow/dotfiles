return {
  "vimichael/floatingtodo.nvim",
  cmd = "Td",
  keys = {
    { "<leader>td", "<cmd>Td<CR>", silent = true, desc = "Toggle floating todo" },
  },
  config = function()
    local todo = require("floatingtodo")
    todo.setup({ target_file = "~/notes/todo.md", width = 0.9, position = "center" })
  end,
}
