# Zen Browser — Rosé Pine × Nebula Workflow Guide

Setup completo do **Zen Browser (`1.26b`)** sincronizado com [`palette.yaml`](../dot_config/colors/palette.yaml), VS Code (`custom.css`), Discord (Vencord), Flow Launcher e o portfólio `guideus.tech`.

## Arquitetura dos arquivos (versionados via `chezmoi`)

| Arquivo | Função |
| :--- | :--- |
| `chrome/userChrome.css` | Importa Nebula + `rose-pine-nebula.css` + traffic lights macOS foscas (direita, com dim inativo `#26222f`) |
| `chrome/rose-pine-nebula.css` | Vidro fumê minimalista, tipografia híbrida (`Inter` + `JetBrainsMono NF`), URL bar flutuante rápida (`0.12s`), Glance, Split View, Essentials e Findbar |
| `chrome/userContent.css` | Páginas internas (`about:*`, `about:config`, `PDF.js`) + imports de DevTools e Web |
| `chrome/rose-pine-devtools.css` | DevTools (Inspector, Console, Network, Debugger), JSON Viewer e `view-source:` em Rosé Pine × Nebula |
| `chrome/rose-pine-web.css` | Overrides leves por CSS vars para GitHub, LeetCode, Google, YouTube, Twitch, MDN e ChatGPT/Claude (comente o `@import` em `userContent.css` para desligar) |
| `user.js` | Betterfox (Fast/Smooth 144Hz/Clean), tema padrão `default-theme@mozilla.org`, fontes corrigidas, scrollbars overlay, `zen.urlbar.behavior = "float"` e Startpage como Homepage |
| `customKeys.json` | `Ctrl+L` preservado para a URL bar flutuante + troca de Spaces (`Ctrl+Alt+1..5`, zero conflito com GlazeWM) |
| `containers.json` | 5 containers com cores Rosé Pine (`Dev` Iris, `Work` Foam, `Study` Gold, `Personal` Rose, `Finance` Love) |
| `.config/zen/vimium-c-options.json` | **Vimium C** estilizado pela paleta + auto-click filtrado (`f`), letras puras home-row para ícones (`s`), `passKeys` (YouTube/GitHub/Gmail/Twitch) e prefixos da stack (`ghs`, `lc`, `cf`, `kt`, `sb`, `pg`, `n4j`, `cve`, `htb`, `dd`) |
| `.config/zen/vimium-options.json` | Fallback Vimium clássico estilizado pela paleta + prefixos de busca da stack |
| `.config/zen/startpage/index.html` | Startpage local offline "Terminal Dossier" (zero CDNs, zero emojis, prompt Starship `λ` + barra de prefixos) |

## Passos rápidos após aplicar o `chezmoi`

1. **Criar os 4 Spaces (`Dev`, `Work`, `Study`, `Personal`) compartilhando seus logins atuais (container padrão `0`):**
   Feche o Zen Browser completamente e execute:
   ```powershell
   python (Join-Path (chezmoi source-path) "zen\apply-zen-spaces.py")
   ```
   *(Faz backup automático em `zen-sessions-backup/`, preserva abas abertas e mantém todos os 4 Spaces no container padrão para não deslogar suas contas. Os 5 containers isolados de `containers.json` continuam disponíveis sob demanda quando quiser isolar alguma aba ou Space.)*

2. **Remover adblocker duplicado (ganho de RAM/CPU):**
   Abra `about:addons` (`Ctrl+Shift+A`) → remova ou desative **AdGuard AdBlocker** (mantenha apenas o **uBlock Origin**).

3. **Importar o Vimium C:**
   Abra as opções do **Vimium C** → *Import Settings* → importe `%USERPROFILE%\.config\zen\vimium-c-options.json` (e desative o Vimium clássico em `Ctrl+Shift+A` se estiver instalado).

4. **Configurar Space Routing automático (opcional, 30s na UI do Zen):**
   Clique nos `...` do nome do Space → *Space Routing Settings*:
   * **Dev:** `github.com`, `localhost`, `127.0.0.1`, `leetcode.com`, `codeforces.com`, `guideus.tech`
   * **Work:** `dev.azure.com`, `portal.azure.com`
   * **Study:** `app.hackthebox.com`, `tryhackme.com`, `developer.mozilla.org`, `devdocs.io`, `neo4j.com`
   * **Personal:** `youtube.com`, `twitch.tv`, `reddit.com`
