return {
	"folke/which-key.nvim",
	event = "VeryLazy",
	opts = {
		preset = "helix",
		plugins = {
			marks = false,
			operators = false,
			windows = false,
			nav = false,
		},
		win = {
			padding = { 0, 1 },
			title = false,
			border = "none",
		},
		icons = {
			breadcrumb = ">>=",
			separator = ":: ",
			group = " ++ ",
			keys = {},
		},
	},
	config = function(_, opts)
		local wk = require("which-key")
		wk.setup(opts)
		wk.add({
			{ "<leader>g", group = "Git (Gitsigns / Diffview)" },
			{ "<leader>x", group = "Diagnostics (Trouble)" },
			{ "<leader>h", group = "Pinned Files (Grapple) & Split" },
			{ "<leader>s", group = "Search & Replace (GrugFar)" },
		})
	end,
	keys = {
		{
			"<leader>?",
			function()
				require("which-key").show({ global = false })
			end,
			desc = "Buffer Local Keymaps (which-key)",
		},
	},
}
