---
applyTo: "**"
---

# Refatoração Segura — Strangler Fig e Branch by Abstraction

Use quando a refatoração envolve: substituição de biblioteca central, reescrita de módulo crítico, migração arquitetural, ou qualquer mudança que não possa ser feita em 1 PR com rollback imediato.

**Não aplicar** para: mudanças de 1-2 funções, renomeações simples, refatorações que cabem em um único PR.

## Princípio Fundamental: Nunca Big Bang

A abordagem "deletar tudo e reescrever" é proibida em código de produção:
- Impossível testar paridade completa antes do deploy
- Rollback requer reverter toda a mudança
- Bugs de paridade só aparecem em produção com usuários reais

**Toda refatoração grande é uma sequência de pequenas mudanças seguras, cada uma deployável e reversível.**

---

## Padrão 1 — Strangler Fig (para módulos/serviços inteiros)

### Fluxo em 5 Passos

**Passo 1 — Criar implementação nova ao lado da antiga (sem remover nada)**

```javascript
// services/payment-legacy.js — não tocar
// services/payment-v2.js — nova implementação com API idêntica
```

**Passo 2 — Criar o Router com Feature Flag**

```javascript
// services/payment.js — router controlando qual versão é usada
export async function processPayment(order) {
  if (featureFlags.isEnabled('payment-v2', order.userId)) {
    return v2Process(order);
  }
  return legacyProcess(order);
}
```

**Passo 3 — Shadow Mode (executa nova versão em paralelo, descarta a resposta, compara resultados)**

**Passo 4 — Rollout Progressivo com critério de parada**

```
0% → shadow mode → 1% (canary) → 10% → 50% → 100%
```

**Critério de parada (reverter imediatamente se):**
- Taxa de erro aumenta > 0.1% na nova versão
- Latência p99 aumenta > 20%
- Business metric cai

**Passo 5 — Deletar a implementação antiga** somente após N dias de estabilidade e zero alertas.

---

## Padrão 2 — Branch by Abstraction (para dependências internas)

### Fluxo em 4 Passos

**Passo 1 — Criar uma abstração (interface/adapter) sobre a implementação atual**

**Passo 2 — Fazer o código existente depender da abstração, não da implementação concreta**

**Passo 3 — Criar a nova implementação por trás da mesma interface**

**Passo 4 — Feature flag para trocar, depois deletar a antiga**

---

## Checklist rápido

- [ ] Existe uma feature flag controlando qual implementação está ativa?
- [ ] As duas implementações têm testes cobrindo o mesmo comportamento?
- [ ] O shadow mode foi ativado e monitorado antes do rollout?
- [ ] O critério de parada está definido (qual métrica dispara rollback)?
- [ ] O critério de "pronto para deletar a versão antiga" está documentado?
- [ ] O rollout é incremental (1% → 10% → 50% → 100%), não imediato?

## O que evitar

- `// TODO: remover a versão antiga depois` sem data/critério definido.
- Shadow mode com dados financeiros reais sem redaction.
- Deletar a implementação antiga antes do período de estabilidade mínimo.
- "Só essa parte é simples, posso reescrever tudo de uma vez."
