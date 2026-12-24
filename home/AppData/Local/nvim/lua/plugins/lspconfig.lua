return {
	{
		"mason-org/mason.nvim",
		cmd = { "Mason", "MasonInstall", "MasonUpdate", "MasonLog", "MasonUninstall", "MasonUninstallAll" },
		init = function()
			-- Adiciona mason/bin ao PATH sem carregar o registry GitHub do Mason no startup
			local sep = vim.fn.has("win32") == 1 and ";" or ":"
			local mason_bin = vim.fn.stdpath("data") .. "/mason/bin"
			if vim.fn.isdirectory(mason_bin) == 1 and not (vim.env.PATH or ""):find(mason_bin, 1, true) then
				vim.env.PATH = mason_bin .. sep .. (vim.env.PATH or "")
			end
		end,
		config = function()
			require("mason").setup({
				PATH = "prepend",
			})
		end,
	},
	{
		"mason-org/mason-lspconfig.nvim",
		cmd = { "LspInstall", "LspUninstall", "Mason" },
		dependencies = { "mason-org/mason.nvim" },
		config = function()
			local ensure_installed = {
				"bashls",
				"omnisharp",
				"lua_ls",
				"templ",
				"html",
				"cssls",
				"emmet_ls",
				"tailwindcss",
				"ts_ls",
				"astro",
				"ols",
				"pyright",
				"clangd",
				"prismals",
				"yamlls",
				"jsonls",
				"eslint",
				"marksman",
				"sqlls",
				"wgsl_analyzer",
				"texlab",
				"intelephense",
				"nim_langserver",
			}

			-- Only ensure gopls when the Go toolchain is available in PATH
			if vim.fn.executable("go") == 1 then
				table.insert(ensure_installed, "gopls")
			end

			require("mason-lspconfig").setup({
				automatic_enable = false,
				ensure_installed = ensure_installed,
			})
		end,
	},
	{
		"neovim/nvim-lspconfig",
		event = { "BufReadPre", "BufNewFile" },
		dependencies = { "saghen/blink.cmp" },
		config = function()
			local capabilities = require("blink.cmp").get_lsp_capabilities()

			-- Apply blink.cmp capabilities to all language servers
			vim.lsp.config("*", {
				capabilities = capabilities,
			})

			vim.lsp.config("purescriptls", {
				filetypes = { "purescript" },
				settings = {
					purescript = {
						addSpagoSources = true,
					},
				},
				flags = {
					debounce_text_changes = 150,
				},
			})

			vim.lsp.config("ocamllsp", {
				cmd = { "ocamllsp", "--stdio" },
				filetypes = { "ocaml", "reason" },
			})

			vim.lsp.config("roc_ls", {
				cmd = { "roc_language_server", "--stdio" },
				filetypes = { "roc" },
			})

			vim.lsp.config("gdscript", {
				filetypes = { "gd", "gdscript", "gdscript3" },
			})

			vim.lsp.config("zls", {
				cmd = { "zls" },
			})

			vim.lsp.config("lua_ls", {
				settings = {
					Lua = {
						diagnostics = {
							globals = { "vim" },
						},
						workspace = {
							checkThirdParty = false,
							library = {
								vim.env.VIMRUNTIME,
								"${3rd}/love2d/library",
							},
						},
						telemetry = {
							enable = false,
						},
					},
				},
			})

			vim.lsp.config("emmet_ls", {
				filetypes = {
					"templ",
					"html",
					"css",
					"php",
					"javascript",
					"javascriptreact",
					"typescriptreact",
					"typescript",
					"jsx",
					"tsx",
				},
			})

			vim.lsp.config("templ", {
				filetypes = { "templ" },
			})

			vim.lsp.config("clangd", {
				cmd = {
					"clangd",
					"--background-index",
					"--pch-storage=memory",
					"--all-scopes-completion",
					"--pretty",
					"--header-insertion=never",
					"-j=4",
					"--inlay-hints",
					"--header-insertion-decorators",
					"--function-arg-placeholders=1",
					"--completion-style=detailed",
				},
				filetypes = { "c", "cpp", "objc", "objcpp" },
				root_markers = { ".git", "src", "Makefile", "CMakeLists.txt", "compile_commands.json" },
				init_options = {
					fallbackFlags = (function()
						local home = (vim.env.USERPROFILE or vim.fn.expand("~")):gsub("\\", "/")
						local mingw = home .. "/scoop/apps/mingw/current"
						return {
							"--target=x86_64-w64-mingw32",
							"-std=c++2a",
							"-x",
							"c++",
							"-I" .. mingw .. "/lib/gcc/x86_64-w64-mingw32/15.2.0/include/c++",
							"-I" .. mingw .. "/lib/gcc/x86_64-w64-mingw32/15.2.0/include/c++/x86_64-w64-mingw32",
							"-I" .. mingw .. "/lib/gcc/x86_64-w64-mingw32/15.2.0/include/c++/backward",
							"-I" .. mingw .. "/lib/gcc/x86_64-w64-mingw32/15.2.0/include",
							"-I" .. mingw .. "/lib/gcc/x86_64-w64-mingw32/15.2.0/include-fixed",
							"-I" .. mingw .. "/x86_64-w64-mingw32/include",
						}
					end)(),
				},
			})

			vim.lsp.config("omnisharp", {
				cmd = { "OmniSharp" },
			})

			vim.lsp.config("fennel_ls", {
				cmd = { "fennel-ls" },
			})

			vim.lsp.config("rescriptls", {
				cmd = { "rescript-language-server", "--stdio" },
				root_markers = { "rescript.json" },
			})

			vim.lsp.config("julials", {
				cmd = {
					"julia",
					"--project=" .. vim.fn.expand("~/.julia/environments/lsp/"),
					"--startup-file=no",
					"--history-file=no",
					"-e",
					[[
            using Pkg
            Pkg.instantiate()
            using LanguageServer
            depot_path = get(ENV, "JULIA_DEPOT_PATH", "")
            project_path = let
              dirname(something(
                Base.load_path_expand((
                  p = get(ENV, "JULIA_PROJECT", nothing);
                  p === nothing ? nothing : isempty(p) ? nothing : p
                )),
                Base.current_project(),
                get(Base.load_path(), 1, nothing),
                Base.load_path_expand("@v#.#"),
              ))
            end
            @info "Running language server" VERSION pwd() project_path depot_path
            server = LanguageServer.LanguageServerInstance(stdin, stdout, project_path, depot_path)
            server.runlinter = true
            run(server)
          ]],
				},
				on_attach = function(_, bufnr)
					vim.bo[bufnr].omnifunc = "v:lua.vim.lsp.omnifunc"
				end,
			})

			vim.lsp.config("c3_lsp", {
				cmd = { "c3lsp" },
				root_markers = { "project.json", "manifest.json", ".git" },
			})

			local servers = {
				"cmake",
				"fortls",
				"purescriptls",
				"ols",
				"ocamllsp",
				"roc_ls",
				"gdscript",
				"astro",
				"nil_ls",
				"sqlls",
				"intelephense",
				"texlab",
				"zls",
				"hls",
				"bashls",
				"lua_ls",
				"wgsl_analyzer",
				"jsonls",
				"gopls",
				"cssls",
				"prismals",
				"yamlls",
				"emmet_ls",
				"templ",
				"ts_ls",
				"eslint",
				"clangd",
				"pyright",
				"marksman",
				"gleam",
				"nim_langserver",
				"omnisharp",
				"fennel_ls",
				"rescriptls",
				"julials",
				"c3_lsp",
			}

			vim.lsp.enable(servers)
		end,
	},
}
