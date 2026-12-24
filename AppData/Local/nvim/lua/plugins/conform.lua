return {
  "stevearc/conform.nvim",
  event = "BufWritePre",
  cmd = "ConformInfo",
  config = function()
    vim.g.disable_autoformat = false
    require("conform").setup({
      formatters_by_ft = {
        purescript = { "purstidy", stop_after_first = true },
        lua = { "stylua", stop_after_first = true },
        ocaml = { "ocamlformat", stop_after_first = true },
        python = { "black" },
        rust = { "rustfmt" },
        javascript = { "prettier", stop_after_first = true },
        javascriptreact = { "prettier", stop_after_first = true },
        typescript = { "prettier", stop_after_first = true },
        typescriptreact = { "prettier", stop_after_first = true },
        astro = { "astro", stop_after_first = true },
        go = { "gofumpt", "golines", "goimports-reviser" },
        c = { "clang_format" },
        cpp = { "clang_format" },
        haskell = { "fourmolu" },
        yaml = { "yamlfmt" },
        html = { "prettier" },
        json = { "prettier" },
        markdown = { "prettier" },
        gleam = { "gleam" },
        asm = { "asmfmt" },
        css = { "prettier", stop_after_first = true },
        fennel = { "fnlfmt" }
      },
      format_on_save = function(_)
        if vim.g.disable_autoformat then
          return
        end
        return {
          timeout_ms = 500,
          lsp_format = "fallback",
        }
      end,
    })
  end,
}
