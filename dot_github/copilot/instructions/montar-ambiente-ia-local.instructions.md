---
applyTo: "**"
---

# Montar Ambiente de Contexto IA Local

Use quando o usuário pedir para criar um ambiente de IA local, criar o contexto `.ai/`, configurar Cursor rules, criar personas e layer boundaries, ou auditar/atualizar um setup `.ai/` existente.

## Antes de começar

1. Analisar árvore de diretórios, stack, monorepo vs multi-repo.
2. Inferir camadas e mapa pasta → persona → layer.
3. Apresentar um plano curto; se o usuário pediu implementar, executar.

## Modo: greenfield vs upgrade

**Se `.ai/` NÃO existir** → fluxo greenfield completo abaixo.

**Se `.ai/` JÁ existir** → modo upgrade:
1. Comparar estrutura existente com o padrão esperado.
2. Preencher gaps apenas (layers faltantes, `.cursorignore` fraco, hooks).
3. Não destruir features `active` do usuário.
4. Re-verificar após as adições.

## Fluxo obrigatório (greenfield)

1. **Analisar** árvore, stack, monorepo vs multi-repo.
2. **Inferir camadas** e mapa pasta → persona → layer.
3. **Gerar** os artefatos:
   - `.ai/context.md` — contexto central do projeto
   - `.ai/agents/` — personas por camada
   - `.ai/layers/` — boundaries e regras por layer
   - `.ai/features/` — features locais ativas
   - `.cursor/rules/00-architecture.mdc` + `.mdc` por layer
   - `.cursorignore` (bloquear `.env`, keys, build artifacts)
   - Bloco Local AI no `.gitignore`
4. **Isolar Git** — `.ai/` não deve ser commitado (contém contexto local, não specs).
5. **Verificar** — confirmar que a estrutura está correta.

## Arquiteturas suportadas

| Estilo | Exemplos de camadas |
|---|---|
| Layered | controller → service → repository → entity |
| Hexagonal | adapters/in, application/domain, adapters/out |
| Next.js | `app/` UI, `components/`, `lib/`/`services/` HTTP, route handlers |
| Django MTV | views → services → models |

## Princípios inegociáveis

- Direção de dependência unidirecional quando layered.
- Personas com **Pode / Não pode** explícitos.
- `.cursorignore` bloqueando `.env`, keys, build artifacts.
- Zero alucinação de stack/contrato — detectar e perguntar ao usuário.
- Nunca commitar. Nunca incluir secrets em `.ai/`.

## O que esta skill NÃO faz

- Não assume stack específica de produto legado.
- Não cria ArchUnit/ESLint/CI de camadas.
- Não faz commit/push.
