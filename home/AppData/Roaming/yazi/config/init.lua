-- Yazi 26.9.1: mime-ext.local / mime-ext.remote são registrados diretamente via
-- [plugin.prepend_fetchers] em yazi.toml (evitando o bug de f.run no mime-ext:setup()).
require("mime-ext.local"):setup {
	fallback_file1 = false,
}

require("full-border"):setup {
	set = "rounded",
}

require("git"):setup {
	order = 1500,
}
