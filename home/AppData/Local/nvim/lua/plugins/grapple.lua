return {
  "cbochs/grapple.nvim",
  dependencies = { "nvim-tree/nvim-web-devicons" },
  cmd = "Grapple",
  keys = {
    { "<leader>ha", "<cmd>Grapple toggle<cr>", desc = "Grapple pin/unpin file" },
    { "<leader>hl", "<cmd>Grapple toggle_tags<cr>", desc = "Grapple pinned files menu" },
    { "<leader>hn", "<cmd>Grapple cycle_tags next<cr>", desc = "Grapple next pinned file" },
    { "<leader>hp", "<cmd>Grapple cycle_tags prev<cr>", desc = "Grapple prev pinned file" },
    { "<leader>1", "<cmd>Grapple select index=1<cr>", desc = "Grapple file #1" },
    { "<leader>2", "<cmd>Grapple select index=2<cr>", desc = "Grapple file #2" },
    { "<leader>3", "<cmd>Grapple select index=3<cr>", desc = "Grapple file #3" },
    { "<leader>4", "<cmd>Grapple select index=4<cr>", desc = "Grapple file #4" },
    { "<leader>5", "<cmd>Grapple select index=5<cr>", desc = "Grapple file #5" },
  },
  opts = {
    scope = "git_branch",
    icons = true,
    status = true,
    win_opts = {
      width = 64,
      height = 12,
      border = "rounded",
      title = " Pinned Files (Grapple) ",
      title_pos = "center",
    },
  },
}
