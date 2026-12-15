-- =============================================================================
-- Neovim Dashboard Highlights — Rose Pine x Nebula (~/.config/colors/palette.yaml)
-- =============================================================================
local M = {}

M.palette = {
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
