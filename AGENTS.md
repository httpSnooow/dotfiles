# Dotfiles Repository (`chezmoi`)

Este repositório gerencia o setup completo de Windows 11 do usuário usando **chezmoi** (`.chezmoiroot` → `home/`), **Scoop**, **winget** e um motor unificado de paletas em `scripts/sync_palette.py`.

## Contexto Completo

Para o mapa completo de ferramentas, caminhos runtime (Scoop/WinGet/AppData), daemons C#/C do GlazeWM, invariantes resolvidos e runbooks, consulte a skill global versionada neste mesmo repo:
- `home/dot_gemini/config/skills/windows-dotfiles-setup/SKILL.md` (e `references/`)
- `README.md` (inventário público e atalhos)

## Regras Rápidas ao Editar Aqui

1. **Fonte vs destino:** edite arquivos em `home/` ou `extras/`, nunca apenas o destino deployado em `$HOME` ou `scoop\persist`.
2. **Hook `run_onchange_after_sync-extra-themes.ps1.tmpl`:** se adicionar/renomear arquivos em `extras/` ou fontes `.cs`/`.c` em `home/dot_glzr/`, atualize os hashes SHA-256 correspondentes no script.
3. **Paletas (`palette.yaml`):** se adicionar ou remover literais de cor em um arquivo listado em `scripts/palette_specs.json`, rode `python scripts/sync_palette.py --respec <rel_path>`.
4. **Validação antes de finalizar:**
   ```powershell
   python scripts/sync_palette.py --check
   pytest scripts/
   chezmoi diff
   ```
