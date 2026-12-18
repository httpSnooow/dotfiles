-- =============================================================================
-- Neovim Dashboard Highlights — Rose Pine x Nebula (~/.config/colors/palette.yaml)
-- =============================================================================
local M = {}

M.palette = require("palette")

M.setup_dashboard_image_colors = function()
  local p = M.palette
  local set = vim.api.nvim_set_hl

  -- Ghost silhouette (vertical Rose Pine x Nebula fade)
  set(0, "AlphaGhostTop",    { fg = p.text })
  set(0, "AlphaGhostUpper",  { fg = p.rose })
  set(0, "AlphaGhostLower",  { fg = p.iris })
  set(0, "AlphaGhostTail",   { fg = p.subtle })

  -- Starship-inspired prompt eyebrow
  set(0, "AlphaPromptBracket", { fg = p.foam })
  set(0, "AlphaPromptUser",    { fg = p.text, bold = true })
  set(0, "AlphaPromptAt",      { fg = p.muted })
  set(0, "AlphaPromptHost",    { fg = p.rose, bold = true })
  set(0, "AlphaPromptPath",    { fg = p.subtle })
  set(0, "AlphaPromptLambda",  { fg = p.iris, bold = true })
  set(0, "AlphaPromptMeta",    { fg = p.muted })

  -- Fastfetch 6-dot Rose Pine palette swatches
  set(0, "AlphaDotLove", { fg = p.love })
  set(0, "AlphaDotGold", { fg = p.gold })
  set(0, "AlphaDotRose", { fg = p.rose })
  set(0, "AlphaDotPine", { fg = p.pine })
  set(0, "AlphaDotFoam", { fg = p.foam })
  set(0, "AlphaDotIris", { fg = p.iris })

  -- Action buttons & footer
  set(0, "AlphaButtonIcon",     { fg = p.iris, bold = true })
  set(0, "AlphaButtonLabel",    { fg = p.text })
  set(0, "AlphaButtonShortcut", { fg = p.rose, bold = true })
  set(0, "AlphaFooter",         { fg = p.muted, italic = true })
end

M.setup_highlights = M.setup_dashboard_image_colors

return M
