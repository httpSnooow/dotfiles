-- Zero-dependency Rose Pine x Nebula fallback colorscheme (palette.yaml)
vim.cmd("hi clear")
if vim.fn.exists("syntax_on") == 1 then
  vim.cmd("syntax reset")
end
vim.g.colors_name = "rose-pine-nebula"

local ok, p = pcall(require, "palette")
if not ok then
  p = {
    base        = "#0c0b0f",
    surface     = "#1a1720",
    overlay     = "#26222f",
    muted       = "#6e6a86",
    subtle      = "#908caa",
    text        = "#f8f2f5",
    love        = "#eb6f92",
    gold        = "#f6c177",
    rose        = "#bea3c7",
    pine        = "#31748f",
    foam        = "#9ccfd8",
    iris        = "#c4a7e7",
    diff_add    = "#16262f",
    diff_delete = "#2d1a26",
    appearance  = "dark",
    transparent = true,
  }
end

vim.o.background = p.appearance or "dark"
local normal_bg = (p.transparent == false) and p.base or "NONE"

local set = vim.api.nvim_set_hl
set(0, "Normal",         { fg = p.text, bg = normal_bg })
set(0, "NormalFloat",    { fg = p.text, bg = p.surface })
set(0, "FloatBorder",    { fg = p.rose, bg = p.surface })
set(0, "Comment",        { fg = p.muted, italic = true })
set(0, "Constant",       { fg = p.gold })
set(0, "String",         { fg = p.gold })
set(0, "Number",         { fg = p.gold })
set(0, "Boolean",        { fg = p.rose })
set(0, "Identifier",     { fg = p.iris })
set(0, "Function",       { fg = p.rose })
set(0, "Statement",      { fg = p.pine })
set(0, "Keyword",        { fg = p.pine })
set(0, "Operator",       { fg = p.subtle })
set(0, "PreProc",        { fg = p.iris })
set(0, "Type",           { fg = p.foam })
set(0, "Special",        { fg = p.foam })
set(0, "Delimiter",      { fg = p.subtle })
set(0, "LineNr",         { fg = p.muted, bg = "NONE" })
set(0, "CursorLineNr",   { fg = p.rose, bold = true })
set(0, "CursorLine",     { bg = p.surface })
set(0, "Visual",         { bg = p.overlay })
set(0, "Search",         { fg = p.base, bg = p.gold })
set(0, "IncSearch",      { fg = p.base, bg = p.rose })
set(0, "Pmenu",          { fg = p.subtle, bg = p.surface })
set(0, "PmenuSel",       { fg = p.text, bg = p.overlay, bold = true })
set(0, "StatusLine",     { fg = p.text, bg = p.surface })
set(0, "StatusLineNC",   { fg = p.muted, bg = "NONE" })
set(0, "WinSeparator",   { fg = p.overlay, bg = "NONE" })
set(0, "Directory",      { fg = p.foam })
set(0, "Title",          { fg = p.rose, bold = true })
set(0, "Error",          { fg = p.love })
set(0, "ErrorMsg",       { fg = p.love })
set(0, "WarningMsg",     { fg = p.gold })
set(0, "DiagnosticError",{ fg = p.love })
set(0, "DiagnosticWarn", { fg = p.gold })
set(0, "DiagnosticInfo", { fg = p.foam })
set(0, "DiagnosticHint", { fg = p.iris })
set(0, "DiffAdd",        { fg = p.pine, bg = p.diff_add })
set(0, "DiffChange",     { fg = p.gold, bg = p.surface })
set(0, "DiffDelete",     { fg = p.love, bg = p.diff_delete })
