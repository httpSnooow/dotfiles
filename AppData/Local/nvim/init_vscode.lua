-- Config enxuta do Neovim para rodar dentro do VS Code (vscode-neovim)
-- Carrega apenas options, motions e keymaps mapeados para ações nativas do VS Code,
-- sem inicializar plugins pesados de UI/LSP do Neovim standalone.

vim.g.mapleader = " "
vim.g.maplocalleader = ","

vim.opt.ignorecase = true
vim.opt.smartcase = true
vim.opt.scrolloff = 5
vim.opt.tabstop = 2
vim.opt.shiftwidth = 2
vim.opt.expandtab = true
vim.opt.softtabstop = 2
vim.opt.clipboard = "unnamedplus"

local km = vim.keymap.set
local vscode = require("vscode")

-- Movimentação e edição (paridade com lua/keymaps.lua)
km("n", "Y", "yy")
km("n", "<leader>t", "bv~")
km("n", "<C-d>", "<C-d>zz")
km("n", "<C-u>", "<C-u>zz")
km("n", "<C-f>", "<C-f>zz")
km("n", "<C-b>", "<C-b>zz")

-- Mover linhas selecionadas no modo visual
km("v", "J", function()
  vscode.action("editor.action.moveLinesDownAction")
end)
km("v", "K", function()
  vscode.action("editor.action.moveLinesUpAction")
end)

-- Splits (mesmos atalhos do Neovim standalone)
km("n", "<leader>vs", function()
  vscode.action("workbench.action.splitEditorRight")
end)
km("n", "<leader>hs", function()
  vscode.action("workbench.action.splitEditorDown")
end)
km("n", "<leader>wc", function()
  vscode.action("workbench.action.closeActiveEditor")
end)

-- Navegação entre splits
km("n", "<C-h>", function()
  vscode.action("workbench.action.navigateLeft")
end)
km("n", "<C-j>", function()
  vscode.action("workbench.action.navigateDown")
end)
km("n", "<C-k>", function()
  vscode.action("workbench.action.navigateUp")
end)
km("n", "<C-l>", function()
  vscode.action("workbench.action.navigateRight")
end)

-- LSP & Diagnósticos nativos do VS Code
km("n", "K", function()
  vscode.action("editor.action.showHover")
end)
km("n", "gd", function()
  vscode.action("editor.action.revealDefinition")
end)
km("n", "gD", function()
  vscode.action("editor.action.revealDeclaration")
end)
km("n", "gr", function()
  vscode.action("editor.action.goToReferences")
end)
km({ "n", "v" }, "<leader>ca", function()
  vscode.action("editor.action.quickFix")
end)
km("n", "<leader>e", function()
  vscode.action("editor.action.showHover")
end)
km("n", "[e", function()
  vscode.action("editor.action.marker.prev")
end)
km("n", "]e", function()
  vscode.action("editor.action.marker.next")
end)
km("n", "[d", function()
  vscode.action("editor.action.marker.prev")
end)
km("n", "]d", function()
  vscode.action("editor.action.marker.next")
end)

-- Produtividade sem chrome (Quick Open, Live Grep, Symbols, Rename, Format, Sidebar, Terminal)
km("n", "<leader>ff", function()
  vscode.action("workbench.action.quickOpen")
end)
km("n", "<leader>fg", function()
  vscode.action("workbench.action.findInFiles")
end)
km("n", "<leader>fs", function()
  vscode.action("workbench.action.gotoSymbol")
end)
km("n", "<leader>rn", function()
  vscode.action("editor.action.rename")
end)
km({ "n", "v" }, "<leader>fm", function()
  vscode.action("editor.action.formatDocument")
end)
km("n", "<leader>b", function()
  vscode.action("workbench.action.toggleSidebarVisibility")
end)
km("n", "<leader>tt", function()
  vscode.action("workbench.action.terminal.toggleTerminal")
end)
