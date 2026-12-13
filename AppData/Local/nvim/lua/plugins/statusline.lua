return {
  "nvim-lualine/lualine.nvim",
  dependencies = { "echasnovski/mini.icons" },
  config = function()
    local p = {
      base    = "#0c0b0f",
      surface = "#1a1720",
      overlay = "#26222f",
      muted   = "#6e6a86",
      subtle  = "#908caa",
      text    = "#f8f2f5",
      love    = "#eb6f92",
      gold    = "#f6c177",
      rose    = "#bea3c7",
      pine    = "#31748f",
      foam    = "#9ccfd8",
      iris    = "#c4a7e7",
    }

    local rose_pine_nebula = {
      normal = {
        a = { bg = p.rose, fg = p.base, gui = "bold" },
        b = { bg = p.overlay, fg = p.rose },
        c = { bg = "NONE", fg = p.subtle },
      },
      insert = {
        a = { bg = p.foam, fg = p.base, gui = "bold" },
        b = { bg = p.overlay, fg = p.foam },
        c = { bg = "NONE", fg = p.subtle },
      },
      visual = {
        a = { bg = p.iris, fg = p.base, gui = "bold" },
        b = { bg = p.overlay, fg = p.iris },
        c = { bg = "NONE", fg = p.subtle },
      },
      replace = {
        a = { bg = p.love, fg = p.base, gui = "bold" },
        b = { bg = p.overlay, fg = p.love },
        c = { bg = "NONE", fg = p.subtle },
      },
      command = {
        a = { bg = p.gold, fg = p.base, gui = "bold" },
        b = { bg = p.overlay, fg = p.gold },
        c = { bg = "NONE", fg = p.subtle },
      },
      inactive = {
        a = { bg = "NONE", fg = p.muted },
        b = { bg = "NONE", fg = p.muted },
        c = { bg = "NONE", fg = p.muted },
      },
    }

    require("lualine").setup({
      options = {
        icons_enabled = false,
        theme = rose_pine_nebula,
        component_separators = "",
        section_separators = "",
      },

      sections = {
        lualine_a = { "mode" },
        lualine_b = { "branch" },
        lualine_c = { "filename" },
        lualine_x = {
          function()
            local encoding = vim.o.fileencoding
            if encoding == "" then
              return vim.bo.fileformat .. " :: " .. vim.bo.filetype
            else
              return encoding .. " :: " .. vim.bo.fileformat .. " :: " .. vim.bo.filetype
            end
          end,
        },
        lualine_y = { "progress" },
        lualine_z = { "location" },
      },
    })
  end,
}
