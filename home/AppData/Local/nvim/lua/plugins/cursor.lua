return {
  "sphamba/smear-cursor.nvim",
  event = "VeryLazy",
  opts = function()
    local ok, p = pcall(require, "palette")
    return {
      -- Comportamento padrão do README oficial
      smear_between_buffers = true,
      smear_between_neighbor_lines = true,
      scroll_buffer_space = true,
      smear_insert_mode = true,

      -- Fundo transparente: recomendado pelo README oficial (WezTerm desenha U+1FBxx via custom_block_glyphs)
      legacy_computing_symbols_support = true,

      -- Cursor em bloco também no insert mode (combina com guicursor em options.lua)
      vertical_bar_cursor_insert_mode = false,

      -- Cores da paleta ativa (SSOT: lua/palette.lua)
      cursor_color = ok and p.rose or "#38c4e5",
      transparent_bg_fallback_color = ok and p.base or "#091318",

      -- Preset comunitário ajustado para WezTerm transparente 60Hz:
      -- cabeça rápida + cauda longa/fluida em H/V (stiffness 0.8 / trailing 0.4 / damping 0.85),
      -- fade linear (gamma = 1) sem borrão marrom de borda no fundo translúcido,
      -- sem recuo inicial (anticipation = 0) e sem flicker no final (distance_stop_animating = 0.4),
      -- com redução de volume suave para manter diagonais longas contínuas sem quebrar os defaults de rasterização.
      stiffness = 0.8,                      -- default 0.6
      trailing_stiffness = 0.4,             -- default 0.45
      stiffness_insert_mode = 0.7,          -- default 0.5
      trailing_stiffness_insert_mode = 0.6, -- default 0.5
      damping = 0.85,                       -- default 0.85
      damping_insert_mode = 0.9,            -- default 0.9
      anticipation = 0,                     -- default 0.2
      distance_stop_animating = 0.4,        -- default 0.1
      gamma = 1,                            -- default 2.2
      volume_reduction_exponent = 0.15,     -- default 0.3
      minimum_volume_factor = 0.85,         -- default 0.7
    }
  end,
}
