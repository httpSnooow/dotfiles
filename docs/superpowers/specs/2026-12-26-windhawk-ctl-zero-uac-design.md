# Design: Controle Zero-UAC do Windhawk (`windhawk-ctl` + ACLs Fail-Closed)

**Data:** 2026-12-26
**Status:** Pronto para aprovação (revisão técnica independente aprovada)
**Repositório:** `C:\Users\forro\.local\share\chezmoi`

---

## 1. Intenção e Motivação

No fluxo atual do setup Windows 11 gerenciado via `chezmoi`, o agente (e scripts não-elevados do usuário `forro`) só possuem permissão de escrita zero-UAC nos **6 mods visuais** da sincronia de paletas (`setup-palette-sync-acl.ps1`). Qualquer outra operação cotidiana no Windhawk — ligar/desligar mods (`apply-hyprland-mod-profile.ps1`), ajustar configurações (`\Settings`) de outros mods, editar filtros `ExcludeCustom`/`Include` ou atualizar exclusões globais de performance (`apply-performance-exclusions.ps1`) — exige interromper o fluxo e pedir ao usuário para abrir um PowerShell como Administrador e colar comandos manualmente.

**Objetivo:** permitir que o agente e o usuário alterem configurações, estados (`Disabled`), filtros por mod e exclusões globais de todos os mods **não-críticos** já instalados no Windhawk sem UAC, por meio de uma CLI única, auditável e com guardrails de segurança, após **uma única execução elevada** de configuração de ACL.

---

## 2. Escopo: Goals, Non-Goals e Anti-Goals

### Goals
1. **Setup de ACL único como Admin (`extras/windhawk/setup-windhawk-ctl-acl.ps1`):** conceder ACE aditiva canônica para o usuário alvo em todos os mods instalados **elegíveis (não-críticos)** (`Mods\<mod>` e `Mods\<mod>\Settings`) e em `HKLM\SOFTWARE\Windhawk\Engine\Settings`.
2. **Proteção *fail-closed* contra mods críticos:** bloquear tanto no setup de ACL quanto na CLI qualquer mod na blocklist estática (`uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows`) **e** qualquer mod cujo `Include` ou `IncludeCustom` contenha processos críticos do sistema/login/compositor (`winlogon`, `logonui`, `lockapp`, `dwm`, `csrss`, `lsass`, `services`, `smss`, `wininit`, `svchost`, `fontdrvhost`, `consent`).
3. **CLI unificada zero-UAC (`extras/windhawk/windhawk-ctl.ps1`):** interface única para listar mods, inspecionar settings, ativar/desativar mods, gravar/remover valores em `\Settings` (com bump automático de `SettingsChangeTime`), editar filtros por mod (`ExcludeCustom`/`IncludeCustom`/`Include`), ler/atualizar `Engine\Settings\Exclude`, exportar backup para o repo e executar rollback do último snapshot.
4. **Segurança operacional integrada:** snapshot JSON automático antes de qualquer mutação, `-DryRun`, modo `-Canary` com watchdog (`dwm.exe`, `explorer.exe`, Event Log `Application Error ID 1000`) + rollback automático, e recusa absoluta de escrita em `LibraryFileName`, `Architecture`, `Version`, `Engine\Settings\Include` e `Engine\Settings\InjectIntoCriticalProcesses`.
5. **Adaptação dos scripts existentes:** atualizar `apply-hyprland-mod-profile.ps1` e `apply-performance-exclusions.ps1` para operarem sem UAC quando as ACLs estiverem aplicadas (degradando graciosamente no Windows Defender quando não-elevado).
6. **Documentação e descoberta para o agente:** atualizar `extras/windhawk/README.md`, `README.md` e a skill `windows-dotfiles-setup` (`references/wm-and-input.md`) para que sessões futuras usem `windhawk-ctl.ps1` diretamente.

### Non-Goals
- Instalar, compilar ou remover mods do Windhawk sem UAC (`C:\ProgramData\Windhawk\ModsSource`, `Engine\Mods\*.dll` e `userprofile.json` permanecem **100% Admin-only**).
- Reiniciar o serviço Windows `Windhawk` (`LocalSystem`) sem UAC.
- Alterar o comportamento da sincronia automática de paletas (`apply-windhawk-theme.ps1` continua restrito aos 6 mods visuais e nunca sobrescreve `windows-11-taskbar-styler` / `WindowGlass`).
- Remover ou quebrar `setup-palette-sync-acl.ps1` (mantido intacto como perfil mínimo para quem só quer sincronia de paleta).

### Anti-Goals (o que caracterizaria falha)
- Qualquer ACE concedida em `uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows` ou qualquer mod direcionado a `dwm.exe` / `winlogon.exe` / `LockApp.exe`.
- Qualquer perda de ACEs de sistema (`SYSTEM`, `Administrators`, `Users`, `Everyone`, `S-1-15-2-1`, `S-1-15-2-2`) ou erro de DACL não-canônica ao aplicar ACLs.
- Permissão `Delete` de chave no Registro ou permissão de escrita em `C:\ProgramData\Windhawk`.
- Qualquer regressão nos 34+ testes existentes de `scripts/test_windhawk_theme.py` ou na sincronia de paletas.

---

## 3. Restrições Técnicas e de Segurança

1. **Workstation single-user (`DESKTOP-T091PRK\forro`):** o usuário já aceitou o modelo de ACL aditiva por chave no `HKLM` na Fase 2B (`setup-palette-sync-acl.ps1`). Como ACLs no Registro do Windows são **por chave** (não por valor), a proteção contra escrita em `LibraryFileName` ou `Engine\Settings\Include` é enforçada pela CLI + pelo fato de `C:\ProgramData\Windhawk\Engine\Mods\` (onde ficam as DLLs compiladas) permanecer Admin-only.
2. **DACL não-canônica do Windhawk:** o próprio Windhawk grava ACEs explícitas (`S-1-15-2-1` e capability SID `S-1-15-3-1024-...`) após ACEs herdadas. Todo script que altera ACL no `HKLM\SOFTWARE\Windhawk` DEVE canonicalizar a DACL (explicit Deny → explicit Allow → inherited Deny → inherited Allow) preservando 100% das ACEs existentes antes de chamar `AddAccessRule`/`RemoveAccessRule`.
3. **Compatibilidade PowerShell 5.1 e 7:** usar APIs `.NET` (`Microsoft.Win32.Registry`) diretamente (sem depender de `PSModulePath` ou cmdlets de registro com bugs de ACL) e evitar parâmetros `[bool]` com valor padrão `$true` que quebram sob `powershell -File` (preferir `[switch]`, ex.: `-SkipRestorePoint`).
4. **Permissão mínima de abertura no Registro:** ao abrir chaves em modo não-elevado, abrir explicitamente com `RegistryRights::QueryValues -bor SetValue` (e `CreateSubKey` somente quando `\Settings` não existir), **nunca** `OpenSubKey($sub, $true)` — pois `writable=$true` solicita `KEY_ALL_ACCESS`/direitos extras que falham com `UnauthorizedAccessException` mesmo quando o usuário possui `SetValue`!
5. **Efeito ao vivo no Windhawk:**
   - Alterações em `\Settings` + incremento monotônico de `SettingsChangeTime` (`REG_DWORD` unsigned 32-bit, usando `0xFFFFFFFFL`) disparam `Wh_ModSettingsChanged` imediatamente.
   - Alterações em `Disabled` (`0`/`1`) são monitoradas pelo Windhawk ao vivo (e `SettingsChangeTime` não precisa ser alterado em `disable`, mas o snapshot captura `Disabled` para rollback).
   - Alterações em `Engine\Settings\Exclude` passam a valer imediatamente para novos processos criados; processos já em execução só descarregam DLLs se o Windhawk for reiniciado (o que a CLI informa em aviso claro, sem exigir Admin).

---

## 4. Abordagens Consideradas

| Abordagem | Resumo | Trade-offs | Decisão |
| :--- | :--- | :--- | :--- |
| **1. ACLs expandidas *fail-closed* + CLI `windhawk-ctl.ps1`** | Evolução direta da Fase 2B: 1 script Admin aplica ACE aditiva em todos os mods não-críticos + `Engine\Settings`; CLI única aplica mudanças com snapshot, guardrails e `-Canary`. | `+` Zero serviço `SYSTEM` custom, zero RAM extra, 100% consistente com Fase 2B, fácil de testar/auditar.<br>`-` ACL por chave (guardrail de `LibraryFileName` fica na CLI + `ProgramData` Admin-only); mod novo instalado no futuro requer re-rodar o setup 1x; não reinicia serviço `Windhawk`. | **Escolhida pelo usuário** |
| **2. Mini-serviço broker C# (Named Pipe) + CLI** | Serviço Windows `LocalSystem` compilado com `csc.exe` recebendo pedidos JSON via Named Pipe restrito ao SID `forro`, enforçando política por valor e permitindo restart do serviço. | `+` Menor privilégio por valor no lado privilegiado, cobre mods futuros automaticamente, pode reiniciar serviço.<br>`-` Código custom rodando como `SYSTEM`, processo residente permanente, maior superfície de manutenção/IPC. | Descartada |
| **3. `sudo.exe` nativo do Windows 11 sob demanda** | Wrapper chamando `sudo pwsh ...` quando precisar de HKLM. | `+` Zero mudança de ACL.<br>`-` Continua exibindo popup UAC em toda operação, indo contra o objetivo central ("sem ficar me pedindo"). | Descartada |

---

## 5. Especificação Detalhada da Arquitetura

### 5.1. Constantes e Política de Segurança Compartilhadas

Tanto `setup-windhawk-ctl-acl.ps1` quanto `windhawk-ctl.ps1` compartilham a mesma política *fail-closed* (mantida coerente entre ambos e validada por testes automatizados):

- **Blocklist estática de mods críticos:**
  - `uxtheme-hook`
  - `lock-screen-clock-styler`
  - `custom-corner-radius`
  - `wobbly-windows`
- **Regex de processos críticos (case-insensitive):**
  `(?i)(^|[|;,\s\\])(winlogon|logonui|lockapp|dwm|csrss|lsass|services|smss|wininit|svchost|fontdrvhost|consent)(\.exe)?($|[|;,\s])`
  - Um mod é classificado como **crítico** se estiver na blocklist estática **ou** se seu valor `Include` **ou** `IncludeCustom` no Registro casar com a regex acima.
- **Valores proibidos em `Mods\<mod>` (nunca graváveis pela CLI):**
  - `LibraryFileName`, `Architecture`, `Version`, `DebugLoggingEnabled` (somente leitura/gerenciados pelo Windhawk).
- **Valores permitidos em `Engine\Settings`:**
  - Exclusivamente `Exclude` (via `get-engine-exclude` / `set-engine-exclude`). Nunca `Include`, `InjectIntoCriticalProcesses`, `ThreadAttachExempt` etc.
- **Direitos da ACE aditiva concedida ao usuário alvo:**
  - `QueryValues | SetValue | EnumerateSubKeys | CreateSubKey` (`InheritanceFlags.None`, `PropagationFlags.None`, `AccessControlType.Allow`) — **sem `Delete` de chave**.
  - Aplicada individualmente em `Mods\<mod>` e `Mods\<mod>\Settings` (somente para mods elegíveis) e em `Engine\Settings`.
- **SIDs de sistema obrigatórios (verificados antes e depois de qualquer edição de ACL em HKLM):**
  - `S-1-5-18`, `S-1-5-32-544`, `S-1-5-32-545`, `S-1-1-0`, `S-1-15-2-1`, `S-1-15-2-2`.

---

### 5.2. `extras/windhawk/setup-windhawk-ctl-acl.ps1` (One-Time Admin Setup)

**Parâmetros:**
- `[string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine"` *(raiz `Engine`, permitindo testar herméticamente em `HKCU:\Software\...` contendo `Mods\` e `Settings`)*
- `[string]$TargetUser = ""` *(default: usuário atual)*
- `[string]$BackupDir = ""` *(default: `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-backups`)*
- `[switch]$SkipRestorePoint` *(evita bug do `[bool]$CreateRestorePoint:$false` sob `powershell -File`)*
- `[switch]$SkipBackup`
- `[switch]$VerifyOnly`
- `[switch]$DryRun`
- `[switch]$Revoke` *(remove a ACE explícita de `$TargetUser` de `Engine\Settings` e de todos os mods **fora** dos 6 mods da paleta em `setup-palette-sync-acl.ps1`, preservando todas as ACEs de sistema — opcionalmente com `-IncludePaletteMods` para revogar tudo)*
- `[switch]$IncludePaletteMods` *(usado apenas junto com `-Revoke`)*

**Comportamento:**
1. Enumera todos os mods em `$RegistryRoot\Mods\*` em ordem alfabética e classifica cada um em **elegível** vs **crítico (bloqueado)** usando blocklist + regex em `Include`/`IncludeCustom`.
2. **`-DryRun`:** lista todos os mods elegíveis, todos os mods críticos pulados (com o motivo) e `Engine\Settings`, sem exigir Admin e sem escrever nada.
3. **`-VerifyOnly`:** (somente leitura, sem exigir Admin)
   - Verifica que **todos** os mods elegíveis (`<mod>` e `<mod>\Settings`, se existir) e `Engine\Settings` possuem ACE de escrita para `$TargetUser` **e** mantêm os 6 SIDs de sistema intactos.
   - **Verificação negativa obrigatória:** verifica que **nenhum** mod crítico possui ACE de escrita para `$TargetUser` (falha com `FAIL:` se algum mod crítico tiver ACE de usuário!).
   - Retorna exit `0` somente se todas as checagens positivas e negativas passarem.
4. **Aplicação (default):**
   - Exige Admin quando `$RegistryRoot` for `HKLM`.
   - Cria Ponto de Restauração (`Pre-Windhawk-Ctl-ACL`, aviso não-fatal em cooldown de 24h) salvo `-SkipRestorePoint`.
   - Salva backup timestamped (`ctl-acl-<timestamp>\{mods-settings.reg,engine-settings.reg,userprofile.json}`) salvo `-SkipBackup`.
   - Para cada mod elegível (`<mod>` + `<mod>\Settings`) e para `Engine\Settings`: valida SIDs de sistema antes → canonicaliza DACL → adiciona ACE aditiva → valida SIDs de sistema depois.
   - Nunca toca nos mods críticos (e registra `SKIP-CRITICAL: <mod> (<motivo>)`).
5. **`-Revoke`:**
   - Exige Admin quando `HKLM`. Canonicaliza DACL e remove apenas ACEs explícitas (não herdadas) de `$TargetUser`, mantendo os 6 SIDs de sistema intactos. Por padrão preserva os 6 mods de paleta (a menos que `-IncludePaletteMods` seja passado).

---

### 5.3. `extras/windhawk/windhawk-ctl.ps1` (CLI Unificada Zero-UAC)

**Assinatura de linha de comando:**
```powershell
& "extras/windhawk/windhawk-ctl.ps1" <Action> [opções]
```

**Parâmetros globais:**
- `[Parameter(Mandatory=$true, Position=0)][ValidateSet("list","get","enable","disable","set-setting","delete-setting","set-mod-filter","get-engine-exclude","set-engine-exclude","rollback","export-backup")][string]$Action`
- `[string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine"`
- `[string]$SnapshotDir = ""` *(default: `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-backups\ctl-last`)*
- `[switch]$DryRun`
- `[switch]$Json`
- `[switch]$Canary`
- `[int]$WatchdogSeconds = 3`
- `[switch]$SimulateWatchdogFailure` *(para testes herméticos do rollback)*

**Ações detalhadas:**

| Ação | Parâmetros específicos | Comportamento |
| :--- | :--- | :--- |
| `list` | `[-ActiveOnly]` `[-Json]` | Lista todos os mods instalados com `Mod`, `Disabled`, `Version`, `Include`, `Critical`, `CriticalReason`, `Writable` (testando ACE efetiva do usuário atual). |
| `get` | `-Mod <nome>` `[-Json]` | Lê metadados (`Disabled`, `Version`, `Include`, `Exclude`, `IncludeCustom`, `ExcludeCustom`, `SettingsChangeTime`) e todos os valores de `\Settings` (nome, tipo, valor). Funciona inclusive para mods críticos (somente leitura). |
| `enable` / `disable` | `-Mod <nome>` `[-Canary]` | Rejeita mod crítico. Abre `Mods\<mod>` com `QueryValues \| SetValue`. Idempotente (`SKIP` se já estiver no estado desejado). Salva snapshot JSON pré-mutação (`ctl-last\<mod>.json`). Grava `Disabled = 0` ou `1` (`REG_DWORD`). Se `-Canary`, monitora `dwm.exe`, `explorer.exe` e Event Log ID 1000 por `$WatchdogSeconds` e faz rollback automático em falha. |
| `set-setting` | `-Mod <nome> -Name <chave> -Value <valor> [-Type String\|DWord\|QWord\|ExpandString\|MultiString]` `[-Canary]` `[-Force]` | Rejeita mod crítico e nomes vazios. Cria subchave `\Settings` se ausente. Quando `-Type` é omitido e o valor já existe, preserva o `RegistryValueKind` atual (usando `String` apenas para valores novos). Idempotente (compara tipo e valor; pula e não faz bump de `SettingsChangeTime` se igual, salvo `-Force`). Salva snapshot pré-mutação, grava valor (com conversão segura `0xFFFFFFFFL` para `DWord`), incrementa `SettingsChangeTime`, executa watchdog se `-Canary`. |
| `delete-setting` | `-Mod <nome> -Name <chave>` `[-Canary]` | Rejeita mod crítico. Idempotente (`SKIP` se valor não existir). Salva snapshot, remove valor de `\Settings`, incrementa `SettingsChangeTime`, executa watchdog se `-Canary`. |
| `set-mod-filter` | `-Mod <nome> [-Include <str>] [-Exclude <str>] [-IncludeCustom <str>] [-ExcludeCustom <str>]` | Rejeita mod crítico. Rejeita se `-Include` ou `-IncludeCustom` casar com a regex de processos críticos. Nunca toca em `LibraryFileName`. Salva snapshot pré-mutação e grava apenas os filtros informados (idempotente). |
| `get-engine-exclude` | `[-Json]` | Lê `Engine\Settings\Exclude` e retorna a lista de processos (um por linha ou array JSON). |
| `set-engine-exclude` | `[-Processes <string[]>]` `[-Add <string[]>]` `[-Remove <string[]>]` | Três modos claros e mutuamente consistentes: `-Processes` substitui a lista completa; `-Add`/`-Remove` fazem merge case-insensitive preservando ordem e deduplicando. Valida formato de nomes de processo (sem pipes embutidos/vazios), salva snapshot em `ctl-last\_engine-settings.json`, grava `Engine\Settings\Exclude` (idempotente) e emite nota lembrando que processos novos já herdam a exclusão imediatamente. |
| `rollback` | `-Mod <nome>` *(ou `-EngineSettings`)* | Restaura o último snapshot JSON salvo (`Disabled`, filtros, todos os valores de `\Settings` removendo extras e restaurando originais, e incrementa `SettingsChangeTime` — ou restaura `Engine\Settings\Exclude`). Rejeita mod crítico. |
| `export-backup` | `[-OutputDir <path>]` *(default: `extras/windhawk`)* | Executa `reg export HKLM\SOFTWARE\Windhawk\Engine\Mods <OutputDir>\mods-settings.reg /y` e copia `C:\ProgramData\Windhawk\userprofile.json` para `<OutputDir>\userprofile.json` (somente leitura em HKLM/ProgramData — 100% zero-UAC). |

**Compatibilidade com nomes de mod especiais:** nomes com `@` (ex.: mods locais `local@...`) devem ser aceitos intactos sem rejeição de regex ou escape indevido (bloqueando apenas `\` e `..` contra path traversal).

**Tratamento de erro de permissão:**
- Se qualquer operação de escrita receber `UnauthorizedAccessException` ou `SecurityException`, falha com exit code `2` e mensagem clara indicando o comando exato de setup elevado (`extras\windhawk\setup-windhawk-ctl-acl.ps1`).

**Regra especial para `icon-resource-redirect` no `-Canary`:**
- Assim como em `apply-windhawk-theme.ps1`, se `-Mod icon-resource-redirect` estiver em `-Canary`, o watchdog monitora `dwm.exe` + Event Log ID 1000 (não trata reinício intencional do `explorer.exe` como crash).

---

### 5.4. Adaptação dos Scripts Existentes

1. **`extras/windhawk/apply-hyprland-mod-profile.ps1`:**
   - Remove o bloqueio prematuro `if ($isHklm -and -not (Test-IsAdministrator))` — em vez disso, abre cada chave alvo com `RegistryKeyPermissionCheck.ReadWriteSubTree` + `RegistryRights.QueryValues -bor RegistryRights.SetValue` (menor privilégio!).
   - Se a abertura falhar com `UnauthorizedAccessException`, lança mensagem clara orientando a rodar `setup-windhawk-ctl-acl.ps1` (ou rodar o script como Admin).
   - Mantém 100% da interface (`-RegistryRoot`, `-BackupDir`, `-SkipBackup`, `-VerifyOnly`, `-DryRun`) e compatibilidade com todos os testes existentes em `scripts/test_windhawk_theme.py`.

2. **`extras/windhawk/apply-performance-exclusions.ps1`:**
   - Remove `#Requires -RunAsAdministrator`.
   - Atualiza `HKLM\SOFTWARE\Windhawk\Engine\Settings\Exclude` e `HKLM\SOFTWARE\Windhawk\Engine\Mods\prevent-focus-stealing\Include` via API `.NET` com permissão mínima (`QueryValues | SetValue`), funcionando **sem UAC** após `setup-windhawk-ctl-acl.ps1`!
   - Adiciona `-RegistryRoot` (default `HKLM:\SOFTWARE\Windhawk\Engine`) e `-DryRun` para testabilidade hermética.
   - Para a seção opcional do Windows Defender (`Add-MpPreference`): se não estiver elevado e `-SkipDefender` não foi passado, emite `WARN:` claro informando que as exclusões do Windhawk foram aplicadas sem UAC e que exclusões do Defender exigem Admin (ou passe `-SkipDefender`), encerrando com exit `0` se a parte do Windhawk teve sucesso.

---

### 5.5. Estratégia de Testes Herméticos (`scripts/test_windhawk_ctl.py`)

Todos os testes rodam contra uma árvore descartável em `HKCU:\Software\ChezmoiWindhawkCtlTest_<uuid>\Engine` (limpa em `finally`, com herança de ACL isolada no root de teste para validar corretamente as checagens negativas de ACE nos mods críticos) antes de qualquer toque no `HKLM`:
1. **Setup de ACL (`setup-windhawk-ctl-acl.ps1`):**
   - `-DryRun` lista elegíveis e marca críticos (`uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows` + um mod sintético com `Include = "dwm.exe"` ou `IncludeCustom = "winlogon.exe"`).
   - Aplicação em árvore com DACL não-canônica: canonicaliza sem perder nenhuma ACE, aplica ACE nos elegíveis + `Engine\Settings`, **não** aplica ACE nos críticos.
   - `-VerifyOnly` passa após setup e **falha** se um mod crítico receber ACE de usuário indevidamente.
   - `-Revoke` remove ACEs dos mods não-paleta e `Engine\Settings` preservando os 6 mods de paleta (e `-Revoke -IncludePaletteMods` remove todos).
2. **CLI (`windhawk-ctl.ps1`):**
   - `list` (tabela e `-Json`) identifica `Critical` e `Writable` corretamente.
   - `get` retorna metadados + `\Settings` (incluindo leitura de mod crítico).
   - `enable` / `disable` idempotentes + snapshot + `rollback`.
   - `set-setting` (String, DWord incl. `0xFFFFFFFF`, MultiString) idempotente, cria `\Settings` se ausente, faz bump monotônico de `SettingsChangeTime` apenas quando muda (ou com `-Force`).
   - `delete-setting` idempotente + bump de `SettingsChangeTime` + `rollback`.
   - `set-mod-filter` atualiza `ExcludeCustom`/`IncludeCustom`/`Include` e **rejeita** qualquer processo crítico (ex.: `dwm.exe`, `winlogon.exe`, `LockApp.exe`).
   - Guardrails: rejeita `enable`/`disable`/`set-setting`/`delete-setting`/`set-mod-filter`/`rollback` em mods críticos (estáticos e dinâmicos via `Include`).
   - `get-engine-exclude` e `set-engine-exclude` (`-Processes`, `-Add`, `-Remove` deduplicados e case-insensitive) + `rollback -EngineSettings`.
   - `-Canary -SimulateWatchdogFailure` reverte automaticamente tanto `set-setting` quanto `disable` e faz bump de `SettingsChangeTime`.
   - `-DryRun` não grava nada nem cria snapshots.
3. **Scripts adaptados:**
   - `apply-hyprland-mod-profile.ps1` continua funcionando sem exigir flag de Admin quando tem acesso à chave.
   - `apply-performance-exclusions.ps1 -RegistryRoot <HKCU> -SkipDefender` atualiza `Engine\Settings\Exclude` e `prevent-focus-stealing\Include` sem Admin.
4. **Regressão:** toda a suíte existente (`pytest scripts/test_windhawk_theme.py scripts/test_windhawk_ctl.py` + `python scripts/sync_palette.py --check`) deve passar 100%.

---

### 5.6. Rollout Ao Vivo (1 Única Execução Elevada)

1. Todos os testes herméticos e revisão concluídos antes de encostar no `HKLM`.
2. Usuário executa **uma única vez** como Administrador:
   ```powershell
   & "C:\Users\forro\.local\share\chezmoi\extras\windhawk\setup-windhawk-ctl-acl.ps1" -TargetUser "DESKTOP-T091PRK\forro" -SkipRestorePoint
   ```
   *(ou sem `-SkipRestorePoint` para tentar criar Ponto de Restauração).*
3. Agente (sem UAC) valida tudo ao vivo:
   - `setup-windhawk-ctl-acl.ps1 -VerifyOnly` (confirma todos os ~41 mods elegíveis + `Engine\Settings` OK e os 4 mods críticos sem ACE de escrita).
   - `windhawk-ctl.ps1 list` (confirma leitura + `Writable=True/False`).
   - Teste canário real inofensivo (ex.: `apply-performance-exclusions.ps1 -SkipDefender` + `windhawk-ctl.ps1 get-engine-exclude`) + checagem de Event Log (`AppErrors1000=0`).
4. Atualização de documentação (`extras/windhawk/README.md`, `README.md`, skill `windows-dotfiles-setup/references/wm-and-input.md`) e `chezmoi apply`.

---

## 6. Decisões Deixadas ao Implementador

- Estrutura interna de helpers compartilhados entre `setup-windhawk-ctl-acl.ps1` e `windhawk-ctl.ps1` (ex.: arquivo helper dot-sourced `extras/windhawk/windhawk-common.ps1` para evitar duplicação da lógica de `Split-RegistryPath`, blocklist/regex crítica, canonicalização de DACL e conversão `DWord`, desde que os scripts continuem portáteis e funcionem tanto via `powershell -File` quanto via `&`).
- Formato exato de saída tabular em `windhawk-ctl.ps1 list` e `get` (mantendo `-Json` estável e parseável por máquinas/agentes).
- Se `export-backup` deve ter caminho default resolvido relativo a `$PSScriptRoot` (recomendado: `$PSScriptRoot`, já que o script vive em `extras/windhawk/`).
