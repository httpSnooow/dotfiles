---
applyTo: "**"
---

# Documentar Decisão — ADR (Architectural Decision Record)

Use quando: introduzir uma abstração não óbvia, mudar um padrão compartilhado, adicionar dependência com impacto arquitetural, ou quando o usuário pede "documente por que foi feito assim".

**Não aplicar** para decisões triviais (nome de variável, formatação, import order).

## Formato do ADR gerado

```markdown
# ADR-NNN: [Título curto — o que foi decidido]

**Data:** YYYY-MM-DD
**Status:** Proposta | Aceita | Substituída por ADR-NNN
**Contexto:** [arquivos/módulos afetados]

## Contexto e Problema

[1-2 parágrafos: qual dor ou limitação motivou a decisão. Ser específico sobre
o código, não genérico.]

## Opções Consideradas

### Opção A — [nome] (escolhida)
[Descrição em 2-3 linhas]
- ✅ [vantagem 1]
- ✅ [vantagem 2]
- ⚠️ [trade-off 1]

### Opção B — [nome] (rejeitada)
[Descrição em 2-3 linhas]
- Motivo da rejeição: [1 frase]

### Opção C — Não fazer nada
- Motivo da rejeição: [1 frase]

## Decisão

[A Opção A foi escolhida porque ...]

## Consequências

**Positivas:**
- [o que melhora]

**Negativas / dívidas aceitas:**
- [o que piora ou o que precisará ser revisado no futuro]

## Quando revisar

[Critério específico: ex. "quando o número de consumidores ultrapassar 5"
ou "quando migrarmos para a versão X do framework"]
```

## Onde salvar

- Por padrão, em `docs/adr/ADR-NNN-titulo-kebab-case.md`
- Se o projeto não tiver pasta `docs/adr/`, criar e mencionar ao usuário
- Verificar o maior número existente e incrementar; começar com `ADR-001` se não houver nenhum

## Checklist rápido

- [ ] O ADR descreve o problema concreto que motivou a decisão?
- [ ] Pelo menos 2 opções foram consideradas (incluindo "não fazer nada")?
- [ ] Os trade-offs da opção escolhida estão explícitos?
- [ ] Há um critério de revisão definido?
- [ ] O arquivo foi salvo em `docs/adr/` com numeração sequencial?

## O que evitar

- Criar ADR para decisões triviais ou temporárias
- Escrever ADRs genéricos ("decidimos usar boas práticas")
- Deixar o status como "Proposta" indefinidamente
