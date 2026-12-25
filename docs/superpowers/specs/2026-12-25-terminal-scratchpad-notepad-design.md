# Terminal Scratchpad Notepad (`micro`) — Design

**Data:** 2026-12-25
**Tamanho:** Mudança pequena (1 pacote Scoop, config + tema no `chezmoi`, 1 target no `sync_palette.py`, 1 função no PowerShell e testes).

## 1. Intenção e Por Quê
Adicionar um bloco de notas minimalista e sem modos no terminal para anotações rápidas dentro do scratchpad do GlazeWM (`Alt+~`), evitando atalhos/modos do Neovim quando o objetivo é apenas abrir, digitar com atalhos comuns (`Ctrl+S/C/V/X/Z/Y/F/A/Q`, `Shift+setas`, mouse) e esconder a janela sem atrito.

## 2. Objetivos, Não-Objetivos e Anti-Objetivos
- **Objetivos:**
  - Fluxo "abrir e digitar" sobre um rascunho único persistente (`~/Documents/scratchpad.md`), com suporte opcional a abrir qualquer arquivo (`pad <arquivo>`).
  - Visual ultra-minimalista e transparente sobre o WezTerm (sem números de linha, sem scrollbar, quebra por palavra, auto-save automático).
  - Totalmente integrado ao setup: `chezmoi`, Scoop (`packages.json`), e tema sincronizado automaticamente por `scripts/sync_palette.py` com qualquer paleta ativa (`gruvbox-dark`, `coastal-meadow`, `rose-pine-nebula`).
- **Não-objetivos:**
  - Não alterar o daemon `glazewm-scratchpad` (`Alt+~` continua abrindo/alternando o terminal no scratchpad; o bloco de notas é chamado dentro dele).
  - Não gerenciar múltiplas notas/vault com `fzf` nem configurar recursos de IDE (LSP, file tree, etc.).
- **Anti-objetivos:**
  - Não pintar fundo opaco por cima da transparência/Acrylic do WezTerm.
  - Não deixar cores hardcoded fora do SSOT (`palette.yaml`) nem versionar as anotações pessoais no repo de dotfiles.

## 3. Restrições
- Todas as configurações devem morar na fonte do `chezmoi` (`home/dot_config/micro/`), aplicadas via `chezmoi apply -v`.
- O tema segue o slot fixo `rose-pine-nebula.micro` gerado programaticamente por `scripts/palette_targets.py`.
- `$env:MICRO_CONFIG_HOME` e `$env:MICRO_TRUECOLOR = "1"` definidos no profile do PowerShell para garantir caminho e truecolor determinísticos no Windows.
- Validação obrigatória: `python scripts/sync_palette.py --check`, `pytest scripts/` e `chezmoi apply -v`.

## 4. Abordagens Consideradas
1. **`micro` em modo zen/bloco de notas (escolhida):** binário único em Go (`main/micro`), atalhos padrão nativos, transparência limpa, `autosave` + `saveundo` embutidos, configuração simples em JSON e tema `.micro` truecolor fácil de gerar pelo `sync_palette.py`. Trade-off: adiciona 1 pacote leve no Scoop (~12 MB) e usa o cursor do WezTerm (sem *smear-cursor*).
2. **`fresh` (`main/fresh`):** editor moderno em Rust com temas JSON e `Ctrl+P`, porém com pegada de mini-IDE (mais chrome) e ainda em `v0.5.x`.
3. **Perfil isolado do Neovim (`nvim -u notepad.lua`):** zero dependência extra e manteria *smear-cursor*, mas Neovim não é modeless — seleção/clipboard e o `Caps Lock → Esc` no Kanata vazam comportamento de Vim.

## 5. Decisões de Implementação (e propostas padrão)
- **Instalação:** `main/micro` instalado via Scoop e registrado em `home/dot_config/scoop/packages.json`.
- **Comando no PowerShell *(proposta)*:** função `pad` em `home/readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1` invocando `micro.exe` direto (sem shim do Scoop, seguindo o padrão de `eza`/`bat`). Sem argumentos abre `~/Documents/scratchpad.md`; com argumentos repassa ao `micro`.
- **Arquivo de rascunho *(proposta)*:** `~/Documents/scratchpad.md` (fora do `chezmoi` para manter notas privadas; extensão `.md` dá realce sutil a títulos, listas e checkboxes sem obrigar sintaxe).
- **Configuração (`home/dot_config/micro/settings.json`) *(proposta)*:**
  - `colorscheme: "rose-pine-nebula"`
  - `ruler: false`, `scrollbar: false`, `softwrap: true`, `wordwrap: true`, `cursorline: false`
  - `autosave: 2` (salva automaticamente a cada 2s), `saveundo: true`, `savecursor: true`, `mkparents: true`, `eofnewline: true`
  - `statusline: true` com formato minimalista (`statusformatl: " $(filename)$(modified)"`, `statusformatr: "$(line)/$(lines) "`), `infobar: true` (aparece apenas para busca `Ctrl+F` / prompts).
- **Tema (`home/dot_config/micro/colorschemes/rose-pine-nebula.micro`):** gerado por `render_micro_theme` em `scripts/palette_targets.py` com `default` sem cor de fundo (transparente), seleção em `base.overlay`, statusline discreta em `base.muted`/`base.subtle` e realce suave de Markdown usando os acentos da paleta ativa.

## 6. O Que Fica Para a Implementação
- Verificar na prática os grupos de highlight de Markdown no `micro 2.0.15` sobre WezTerm transparente e ajustar `render_micro_theme` se necessário.
- Adicionar testes em `scripts/test_sync_palette.py` e `scripts/test_terminal_workflow.py`, atualizar `README.md` e a skill `windows-dotfiles-setup`.
