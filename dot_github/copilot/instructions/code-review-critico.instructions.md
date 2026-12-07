---
applyTo: "**"
---

# Code Review Crítico — Olhar de Staff Engineer

Use quando o usuário: colar um trecho de código pedindo revisão, pedir para revisar um PR ou diff, querer auditoria de qualidade em código legado, ou perguntar "o que está errado com esse código?".

## Postura de Revisão

Todo comentário deve seguir o formato **Observação → Impacto → Sugestão**. Crítica sem sugestão é ruído. Cada observação deve ser acionável.

## As 7 Dimensões de Revisão

### 1 — Acoplamento e Coesão
- Uma função ou classe que conhece os detalhes de implementação de outra
- Módulos que importam de 5+ lugares diferentes sem abstração
- `new ConcreteClass()` dentro de lógica de negócio (impossibilita teste)
- Perguntar: se eu mudar X, quantos outros arquivos precisam mudar?

### 2 — Naming Smells
- `data`, `result`, `response` — sem contexto; use `usuarioAtivo`, `pedidoProcessado`
- `manager`, `helper`, `utils` — sem responsabilidade definida; nomear pelo que faz
- `doSomething`, `process`, `handle` — verbo genérico; use `processarPagamento`, `validarCupom`
- `flag`, `temp`, `x` fora de loops — nome que exprime a intenção

### 3 — Complexidade Ciclomática
- > 5 branches (if/else, switch, ternários aninhados) → sinalizar
- > 3 níveis de indentação → sinalizar ("pyramid of doom")
- Guard clauses ausentes — usar early returns

### 4 — Testabilidade
- `new ConcreteClass()` dentro da função (acoplamento a implementação)
- Acesso direto a `Date.now()`, `Math.random()`, `process.env` dentro da lógica
- Side-effects escondidos (função que "valida" mas também salva no banco)
- Dependência de estado global ou singleton

### 5 — Segurança
- [ ] Secrets ou tokens hardcoded?
- [ ] PII em logs?
- [ ] SQL construído por concatenação?
- [ ] IDOR — acesso por ID sem verificação de propriedade?
- [ ] `innerHTML` com input não sanitizado?
- [ ] CSRF em formulário POST com cookie auth?

### 6 — Performance
- [ ] Query N+1 (query dentro de loop)?
- [ ] `SELECT *` em queries de produção?
- [ ] Paginação com OFFSET grande?
- [ ] Coleção inteira carregada em memória?

### 7 — Cobertura de Testes
- Os testes cobrem caminhos de erro ou apenas o happy path?
- Há lógica crítica sem nenhum teste?
- Os testes testam comportamento ou detalhes de implementação?

## Formato do Review

```
## Code Review — [nome do arquivo/PR]

### 🔴 Bloqueadores (precisam ser corrigidos antes de merge)
1. [Observação] → [Impacto] → [Sugestão]

### 🟡 Melhorias Importantes (não bloqueiam, mas devem ser endereçadas em breve)
1. [Observação] → [Impacto] → [Sugestão]

### 🟢 Sugestões (nice-to-have, não bloqueia)
1. [Observação] → [Impacto] → [Sugestão]

### ✅ O que está bem feito
- [O que foi bem feito e por quê]
```

**Regra:** sempre ter uma seção de elogios. Code review só com críticas cria cultura de medo.

## O que evitar

- Revisar estilo/formatação se há linter configurado — deixar para o CI.
- Dar opiniões pessoais sem justificativa técnica.
- Bloquear por nitpicks — diferenciar bloqueador de sugestão.
