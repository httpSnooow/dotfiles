-- Config enxuta do Neovim para rodar dentro do VS Code (vscode-neovim)
-- Alinhada 1:1 com o Neovim standalone (keymaps.lua, telescope, grapple, gitsigns,
-- diffview, trouble, grug-far, yazi, zen-mode, mini.surround, flash), carregando
-- apenas plugins headless leves sem UI/LSP pesados.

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

-- Helper para carregar plugins já instalados pelo lazy.nvim sem overhead do manager
local lazy_root = vim.fn.stdpath("data") .. "/lazy"
local function add_lazy_plugin(name)
  local path = lazy_root .. "/" .. name
  if vim.fn.isdirectory(path) == 1 then
    vim.opt.rtp:prepend(path)
    return true
  end
  return false
end

local function open_in_vscode(path)
  vscode.eval_async(
    "const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(args)); await vscode.window.showTextDocument(doc, { preview: false });",
    { args = path }
  )
end

-- ============================================================================
-- Plugins headless (paridade com Neovim standalone)
-- ============================================================================

-- 1) mini.surround (lua/plugins/fmt_utils.lua)
if add_lazy_plugin("mini.surround") then
  local ok, surround = pcall(require, "mini.surround")
  if ok then
    surround.setup({
      highlight_duration = 500,
      mappings = {
        add = "sa",
        delete = "sd",
        find = "sf",
        find_left = "sF",
        highlight = "sh",
        replace = "sr",
        update_n_lines = "sn",
        suffix_last = "l",
        suffix_next = "n",
      },
      n_lines = 20,
      respect_selection_type = false,
      search_method = "cover",
      silent = false,
    })
  end
end

-- 2) flash.nvim (lua/plugins/flash.lua)
if add_lazy_plugin("flash.nvim") then
  local ok, flash = pcall(require, "flash")
  if ok then
    flash.setup({})
    km({ "n", "x", "o" }, "zk", function()
      flash.jump()
    end, { desc = "Flash" })
    km("o", "r", function()
      flash.remote()
    end, { desc = "Remote Flash" })
    km("c", "<c-s>", function()
      flash.toggle()
    end, { desc = "Toggle Flash Search" })
  end
end

-- 3) grapple.nvim (lua/plugins/grapple.lua — compartilha o mesmo store git_branch)
if add_lazy_plugin("grapple.nvim") then
  local ok, grapple = pcall(require, "grapple")
  if ok then
    grapple.setup({
      scope = "git_branch",
      icons = false,
      status = false,
      command = open_in_vscode,
    })

    km("n", "<leader>ha", function()
      grapple.toggle()
      local idx = grapple.name_or_index()
      local name = vim.fn.expand("%:t")
      if idx then
        vscode.notify(string.format("Grapple: [%s] %s", tostring(idx), name))
      else
        vscode.notify(string.format("Grapple: removido %s", name))
      end
    end, { desc = "Grapple pin/unpin file" })

    km("n", "<leader>hl", function()
      local tags = grapple.tags() or {}
      if #tags == 0 then
        vscode.notify("Grapple: nenhum arquivo fixado neste branch (<leader>ha para fixar)")
        return
      end
      local items = {}
      for i, tag in ipairs(tags) do
        table.insert(items, {
          label = string.format("%d. %s", i, vim.fn.fnamemodify(tag.path, ":t")),
          description = vim.fn.fnamemodify(tag.path, ":~:."),
          path = tag.path,
        })
      end
      vscode.eval_async(
        [[
          const picked = await vscode.window.showQuickPick(args, {
            placeHolder: "Grapple — arquivos fixados (git branch)",
            matchOnDescription: true,
          });
          if (picked) {
            const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(picked.path));
            await vscode.window.showTextDocument(doc, { preview: false });
          }
        ]],
        { args = items }
      )
    end, { desc = "Grapple pinned files menu" })

    km("n", "<leader>hn", function()
      grapple.cycle_tags("next")
    end, { desc = "Grapple next pinned file" })

    km("n", "<leader>hp", function()
      grapple.cycle_tags("prev")
    end, { desc = "Grapple prev pinned file" })

    for i = 1, 5 do
      km("n", "<leader>" .. i, function()
        grapple.select({ index = i })
      end, { desc = "Grapple file #" .. i })
    end
  end
end

-- ============================================================================
-- Movimentação, edição e comentários (lua/keymaps.lua + Comment.nvim)
-- ============================================================================
km("n", "Y", "yy")
km("n", "<leader>t", "bv~")
km("n", "<C-d>", "<C-d>zz")
km("n", "<C-u>", "<C-u>zz")
km("n", "<C-f>", "<C-f>zz")
km("n", "<C-b>", "<C-b>zz")

-- Alternar instantaneamente entre os 2 últimos arquivos (ping-pong sem abas)
km("n", "<leader><leader>", function()
  vscode.action("workbench.action.openPreviousRecentlyUsedEditorInGroup")
end)

-- Mover linhas selecionadas no modo visual
km("v", "J", function()
  vscode.action("editor.action.moveLinesDownAction")
end)
km("v", "K", function()
  vscode.action("editor.action.moveLinesUpAction")
end)

-- Comentários (Comment.nvim: gcc / gc em visual — usa comentar nativo do VS Code para JSX/TSX/CSS)
km("n", "gcc", function()
  vscode.action("editor.action.commentLine")
end)
km("v", "gc", function()
  vscode.action("editor.action.commentLine")
end)

-- ============================================================================
-- Splits, Resize & ZenMode (lua/keymaps.lua + zen.lua)
-- ============================================================================
km("n", "<leader>vs", function()
  vscode.action("workbench.action.splitEditorRight")
end)
km("n", "<leader>hs", function()
  vscode.action("workbench.action.splitEditorDown")
end)
km("n", "<leader>wc", function()
  vscode.action("workbench.action.closeActiveEditor")
end)

km("n", "=", function()
  vscode.action("workbench.action.increaseViewWidth")
end)
km("n", "-", function()
  vscode.action("workbench.action.decreaseViewWidth")
end)
km("n", "+", function()
  vscode.action("workbench.action.increaseViewHeight")
end)
km("n", "^", function()
  vscode.action("workbench.action.decreaseViewHeight")
end)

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

km("n", "<leader>zz", function()
  vscode.action("workbench.action.toggleZenMode")
end)

-- ============================================================================
-- LSP, Diagnósticos & Trouble (lua/keymaps.lua + trouble.lua)
-- ============================================================================
km("n", "K", function()
  vscode.action("editor.action.showHover")
end)
km("n", "<leader>e", function()
  vscode.action("editor.action.showHover")
end)
km("n", "gd", function()
  vscode.action("editor.action.revealDefinition")
end)
km("n", "gD", function()
  vscode.action("editor.action.revealDeclaration")
end)
km("n", "gi", function()
  vscode.action("editor.action.goToImplementation")
end)
km("n", "gt", function()
  vscode.action("editor.action.goToTypeDefinition")
end)
km("n", "gr", function()
  vscode.action("editor.action.goToReferences")
end)
km({ "n", "v" }, "<leader>ca", function()
  vscode.action("editor.action.quickFix")
end)
km("n", "<leader>rn", function()
  vscode.action("editor.action.rename")
end)
km({ "n", "v" }, "<leader>fm", function()
  vscode.action("editor.action.formatDocument")
end)

-- Paridade exata com keymaps.lua: [e = próximo erro, ]e = erro anterior
km("n", "[e", function()
  vscode.action("editor.action.marker.next")
end)
km("n", "]e", function()
  vscode.action("editor.action.marker.prev")
end)
km("n", "[d", function()
  vscode.action("editor.action.marker.prev")
end)
km("n", "]d", function()
  vscode.action("editor.action.marker.next")
end)

-- Trouble (trouble.lua)
km("n", "<leader>xx", function()
  vscode.action("workbench.actions.view.problems")
end)
km("n", "<leader>xX", function()
  vscode.action("workbench.actions.view.problems")
end)
km("n", "<leader>xs", function()
  vscode.action("outline.focus")
end)
km("n", "<leader>xr", function()
  vscode.action("references-view.findReferences")
end)

-- ============================================================================
-- Buscas, Símbolos & File Managers (telescope.lua + yazi.lua)
-- ============================================================================
-- Find files (<leader>jk do Telescope + alias <leader>ff)
km("n", "<leader>jk", function()
  vscode.action("workbench.action.quickOpen")
end)
km("n", "<leader>ff", function()
  vscode.action("workbench.action.quickOpen")
end)
-- Live grep
km("n", "<leader>fg", function()
  vscode.action("workbench.action.findInFiles")
end)
-- Diagnostics picker (<leader>fd do Telescope)
km("n", "<leader>fd", function()
  vscode.action("workbench.actions.view.problems")
end)
-- Document symbols (<leader>ds do Telescope + alias <leader>fs)
km("n", "<leader>ds", function()
  vscode.action("workbench.action.gotoSymbol")
end)
km("n", "<leader>fs", function()
  vscode.action("workbench.action.gotoSymbol")
end)
-- Workspace symbols (<leader>ws do Telescope + alias <leader>fS)
km("n", "<leader>ws", function()
  vscode.action("workbench.action.showAllSymbols")
end)
km("n", "<leader>fS", function()
  vscode.action("workbench.action.showAllSymbols")
end)
-- Command palette (<leader>fp do Telescope builtins)
km("n", "<leader>fp", function()
  vscode.action("workbench.action.showCommands")
end)
-- Colorscheme picker (<C-n> de keymaps.lua)
km("n", "<C-n>", function()
  vscode.action("workbench.action.selectTheme")
end)
-- Explorer / Yazi (<leader>n = arquivo atual, <leader>fb / <leader>cw = Explorer, <leader>b = toggle)
km("n", "<leader>n", function()
  vscode.action("workbench.files.action.showActiveFileInExplorer")
end)
km("n", "<leader>fb", function()
  vscode.action("workbench.view.explorer")
end)
km("n", "<leader>cw", function()
  vscode.action("workbench.view.explorer")
end)
km("n", "<leader>b", function()
  vscode.action("workbench.action.toggleSidebarVisibility")
end)
km("n", "<leader>tt", function()
  vscode.action("workbench.action.terminal.toggleTerminal")
end)

-- ============================================================================
-- Search & Replace (grug-far.lua)
-- ============================================================================
km("n", "<leader>sr", function()
  vscode.action("workbench.action.replaceInFiles")
end)
km("n", "<leader>sw", function()
  vscode.action("workbench.action.replaceInFiles", {
    args = { query = vim.fn.expand("<cword>") },
  })
end)
km("v", "<leader>sw", function()
  vscode.action("workbench.action.replaceInFiles")
end)
km("n", "<leader>sf", function()
  vscode.action("editor.action.startFindReplaceAction")
end)

-- ============================================================================
-- Git hunks & Diffview (gitsigns.lua + diffview.lua)
-- ============================================================================
km("n", "]h", function()
  vscode.action("workbench.action.editor.nextChange")
end)
km("n", "[h", function()
  vscode.action("workbench.action.editor.previousChange")
end)
km({ "n", "v" }, "<leader>gs", function()
  vscode.action("git.stageSelectedRanges")
end)
km({ "n", "v" }, "<leader>gr", function()
  vscode.action("git.revertSelectedRanges")
end)
km("n", "<leader>gS", function()
  vscode.action("git.stage")
end)
km({ "n", "v" }, "<leader>gu", function()
  vscode.action("git.unstageSelectedRanges")
end)
km("n", "<leader>gp", function()
  vscode.action("editor.action.dirtydiff.next")
end)
km("n", "<leader>gd", function()
  vscode.action("git.openChange")
end)
km("n", "<leader>gD", function()
  vscode.action("workbench.action.closeActiveEditor")
end)
km("n", "<leader>gh", function()
  vscode.action("git-graph.view")
end)
km("n", "<leader>gH", function()
  vscode.action("git-graph.view")
end)
km("n", "<leader>gg", function()
  vscode.action("workbench.view.scm")
end)

-- ============================================================================
-- Markdown, Todo & Ajuda (mdprev.lua + todo.lua + whichkey.lua)
-- ============================================================================
km("n", "<leader>mdn", function()
  vscode.action("markdown.showPreviewToSide")
end)
km("n", "<leader>mds", function()
  vscode.action("workbench.action.closeActiveEditor")
end)
km("n", "<leader>td", function()
  open_in_vscode(vim.fn.expand("~/notes/todo.md"))
end)
km("n", "<leader>?", function()
  vscode.action("workbench.action.openGlobalKeybindings")
end)
