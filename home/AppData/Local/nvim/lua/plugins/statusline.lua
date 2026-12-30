return {
  "nvim-lualine/lualine.nvim",
  event = "VeryLazy",
  dependencies = { "nvim-tree/nvim-web-devicons" },
  config = function()
    local p = require("palette")
    local lualine = require("lualine")

    local function mode_section(accent)
      return {
        a = { bg = accent, fg = p.base, gui = "bold" },
        b = { bg = p.overlay, fg = accent },
        c = { bg = "NONE", fg = p.subtle },
        x = { bg = "NONE", fg = p.subtle },
        y = { bg = p.overlay, fg = p.text },
        z = { bg = accent, fg = p.base, gui = "bold" },
      }
    end

    local palette_theme = {
      normal = mode_section(p.rose),
      insert = mode_section(p.foam),
      visual = mode_section(p.iris),
      replace = mode_section(p.love),
      command = mode_section(p.gold),
      terminal = mode_section(p.pine),
      inactive = {
        a = { bg = "NONE", fg = p.muted },
        b = { bg = "NONE", fg = p.muted },
        c = { bg = "NONE", fg = p.muted },
        x = { bg = "NONE", fg = p.muted },
        y = { bg = "NONE", fg = p.muted },
        z = { bg = "NONE", fg = p.muted },
      },
    }

    local function wide(min_cols)
      return function()
        return vim.o.columns >= min_cols
      end
    end

    local function macro_recording()
      local reg = vim.fn.reg_recording()
      if reg == "" then
        return ""
      end
      return "󰑋 @" .. reg
    end

    local function search_count()
      if vim.v.hlsearch == 0 then
        return ""
      end
      local ok, sc = pcall(vim.fn.searchcount, { maxcount = 999, timeout = 200 })
      if not ok or not sc or (sc.total or 0) == 0 then
        return ""
      end
      if sc.incomplete == 1 then
        return " ?/?"
      end
      local max = sc.maxcount or 999
      local current = sc.current > max and (">" .. max) or tostring(sc.current)
      local total = sc.total > max and (">" .. max) or tostring(sc.total)
      return " " .. current .. "/" .. total
    end

    local function format_status()
      if vim.g.disable_autoformat or vim.b.disable_autoformat then
        return "󰉥 fmt:off"
      end
      return ""
    end

    local function grapple_status()
      if not package.loaded["grapple"] then
        return ""
      end
      local ok, grapple = pcall(require, "grapple")
      if not ok or not grapple.exists() then
        return ""
      end
      local idx = grapple.name_or_index()
      return idx and ("󰛢 " .. tostring(idx)) or ""
    end

    local function non_default_fileinfo()
      local parts = {}
      local enc = vim.bo.fileencoding
      if enc ~= "" and enc:lower() ~= "utf-8" then
        table.insert(parts, enc:upper())
      end
      local ff = vim.bo.fileformat
      if ff ~= "" and ff ~= "unix" then
        table.insert(parts, ff == "dos" and "CRLF" or ff:upper())
      end
      return table.concat(parts, " ")
    end

    local function lsp_clients()
      local clients = vim.lsp.get_clients({ bufnr = 0 })
      if #clients == 0 then
        return ""
      end
      local seen, names = {}, {}
      for _, client in ipairs(clients) do
        if client.name and not seen[client.name] then
          seen[client.name] = true
          table.insert(names, client.name)
        end
      end
      if #names == 0 then
        return ""
      end
      if #names > 2 then
        return " " .. names[1] .. ", " .. names[2] .. " +" .. (#names - 2)
      end
      return " " .. table.concat(names, ", ")
    end

    lualine.setup({
      options = {
        icons_enabled = true,
        theme = palette_theme,
        component_separators = { left = "", right = "" },
        section_separators = { left = "", right = "" },
        disabled_filetypes = {
          statusline = { "alpha" },
          winbar = {},
        },
        globalstatus = true,
        refresh = {
          statusline = 150,
          tabline = 1000,
          winbar = 1000,
        },
      },

      sections = {
        lualine_a = {
          {
            "mode",
            icon = "",
          },
        },
        lualine_b = {
          {
            "branch",
            icon = "",
            fmt = function(str)
              if #str > 24 then
                return str:sub(1, 23) .. "…"
              end
              return str
            end,
          },
          {
            "diff",
            colored = true,
            diff_color = {
              added = { fg = p.pine },
              modified = { fg = p.gold },
              removed = { fg = p.love },
            },
            symbols = { added = "+", modified = "~", removed = "-" },
            cond = wide(80),
          },
        },
        lualine_c = {
          {
            "filetype",
            icon_only = true,
            padding = { left = 1, right = 0 },
          },
          {
            "filename",
            path = 1,
            shorting_target = 40,
            color = { fg = p.text },
            padding = { left = 0, right = 1 },
            symbols = {
              modified = "[+]",
              readonly = "",
              unnamed = "[No Name]",
              newfile = "[New]",
            },
          },
          {
            grapple_status,
            color = { fg = p.iris, gui = "bold" },
            padding = { left = 0, right = 1 },
          },
          {
            "diagnostics",
            sources = { "nvim_diagnostic" },
            sections = { "error", "warn", "info", "hint" },
            symbols = { error = " ", warn = " ", info = " ", hint = "󰌵 " },
            diagnostics_color = {
              error = { fg = p.love },
              warn = { fg = p.gold },
              info = { fg = p.foam },
              hint = { fg = p.iris },
            },
            colored = true,
            update_in_insert = false,
          },
        },
        lualine_x = {
          {
            macro_recording,
            color = { fg = p.love, gui = "bold" },
          },
          {
            search_count,
            color = { fg = p.gold },
          },
          {
            format_status,
            color = { fg = p.muted },
          },
          {
            non_default_fileinfo,
            color = { fg = p.subtle },
            cond = wide(90),
          },
        },
        lualine_y = {
          {
            function()
              local text = lsp_clients()
              if text == "" then
                return ""
              end
              if vim.o.columns >= 70 and vim.bo.filetype ~= "" then
                return text .. " "
              end
              return text .. " "
            end,
            color = { fg = p.foam },
            cond = wide(90),
            padding = { left = 1, right = 0 },
          },
          {
            "filetype",
            colored = false,
            icons_enabled = false,
            cond = wide(70),
            padding = { left = 1, right = 1 },
          },
        },
        lualine_z = {
          {
            function()
              return string.format("%d:%d", vim.fn.line("."), vim.fn.col("."))
            end,
            padding = { left = 1, right = 1 },
          },
          {
            "progress",
            fmt = function(str)
              return " " .. str
            end,
            padding = { left = 0, right = 1 },
          },
        },
      },

      inactive_sections = {
        lualine_a = {},
        lualine_b = {},
        lualine_c = { { "filename", path = 1 } },
        lualine_x = { "location" },
        lualine_y = {},
        lualine_z = {},
      },
    })

    local refresh_group = vim.api.nvim_create_augroup("CustomLualineRefresh", { clear = true })
    vim.api.nvim_create_autocmd({ "RecordingEnter", "LspAttach", "LspDetach" }, {
      group = refresh_group,
      callback = function()
        pcall(lualine.refresh, { place = { "statusline" } })
      end,
    })
    vim.api.nvim_create_autocmd("RecordingLeave", {
      group = refresh_group,
      callback = function()
        vim.defer_fn(function()
          pcall(lualine.refresh, { place = { "statusline" } })
        end, 50)
      end,
    })
  end,
}
