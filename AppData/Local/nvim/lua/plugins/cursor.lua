return {
  "sphamba/smear-cursor.nvim",
  event = "VeryLazy",
  opts = function()
    local ok, p = pcall(require, "palette")
    return {
      enabled = true,

      -- Rastro completo: entre splits/buffers, linhas vizinhas, 1 caractere, insert e cmdline
      smear_between_buffers = true,
      smear_between_neighbor_lines = true,
      min_horizontal_distance_smear = 0,
      min_vertical_distance_smear = 0,
      smear_insert_mode = true,
      smear_to_cmd = true,
      scroll_buffer_space = true,

      -- Evita blocos invertidos (sombra/quadrado preto) em fundo transparente;
      -- o WezTerm desenha os blocos U+1FBxx nativamente via custom_block_glyphs = true
      legacy_computing_symbols_support = true,

      -- Cursor em bloco tambem no insert mode (combina com guicursor em options.lua)
      vertical_bar_cursor_insert_mode = false,

      -- Cores alinhadas com a paleta / fundo transparente do WezTerm
      cursor_color = ok and p.rose or "#38c4e5",
      transparent_bg_fallback_color = ok and p.base or "#091318",

      -- Fisica mais duradoura e visivel (inclusive em saltos de 1 caractere)
      time_interval = 7,
      stiffness = 0.55,
      trailing_stiffness = 0.22,
      trailing_exponent = 1.5,
      damping = 0.8,
      stiffness_insert_mode = 0.5,
      trailing_stiffness_insert_mode = 0.25,
      damping_insert_mode = 0.85,
      max_length_insert_mode = 3.0,
      distance_stop_animating = 0.05,
      matrix_pixel_threshold = 0.4,
      gradient_exponent = 0.6,
    }
  end,
}
