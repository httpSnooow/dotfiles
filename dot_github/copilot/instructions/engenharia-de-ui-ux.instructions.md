---
applyTo: "**"
---

# Engenharia de UI/UX

Use ao criar, refatorar ou atualizar elementos de interface gráfica no frontend (componentes, modais, cards, páginas, layouts) ou integrar dados na camada visual.

## Fluxo

1. **Fundação e Grid (8px)**: Aplicar espaçamentos, margens e dimensionamentos usando estritamente o sistema de Grid de 8px (ex: 8, 16, 24, 32). Utilizar exclusivamente Design Tokens (variáveis do Tailwind, CSS Vars) no lugar de valores arbitrários.

2. **Arquitetura dos 5 Estados (UX Defensiva)**: Mapear e implementar explicitamente todos os cenários:
   - *Ideal State* (dados carregados)
   - *Loading State* (Skeletons/Shimmers — nunca spinners globais que causam Layout Shift)
   - *Empty State* (sem dados)
   - *Error State* (falhas com opção de Retry)
   - *Partial State*

3. **Acessibilidade (A11y/WCAG)**: Suporte nativo a leitores de tela (`aria-*`, `role`), navegação via teclado (`:focus-visible`), alvos de toque mínimo de 44x44px.

4. **Hierarquia e Micro-interações**: Feedbacks visuais imediatos para todas as ações (`:hover`, `:active`, `:disabled`). Máximo 3 tamanhos/pesos tipográficos por contexto.

5. **Responsividade Mobile-First**:
   - Estilos base para o menor breakpoint, sobreposições (`@media min-width`) para maiores.
   - Breakpoints: `sm=640px`, `md=768px`, `lg=1024px`, `xl=1280px`.
   - Nunca usar larguras fixas em componentes reutilizáveis — usar `max-width` + `width: 100%`.
   - Testar mentalmente em **375px (iPhone SE)** antes de considerar pronto.

## Checklist rápido

- [ ] Cores, margens e tipografia utilizam Design Tokens (nada de valores hardcoded)?
- [ ] O componente trata Loading (Skeleton), Error e Empty de forma fluida?
- [ ] Elementos interativos têm área de clique acessível, suporte a teclado e outline de foco?
- [ ] Ações destrutivas têm confirmação? Ações assíncronas fornecem feedback imediato?
- [ ] O componente funciona em 375px sem scroll horizontal ou conteúdo cortado?
- [ ] Skeletons têm dimensões explícitas (width + height) para evitar Layout Shift?

## O que evitar

- Criar telas baseadas apenas no "caminho feliz" (dados perfeitos no instante zero).
- Usar cores hexadecimais brutas e valores fixos no CSS.
- Spinners globais que empurram o conteúdo (Layout Shift).
- Botões muito pequenos para interação em mobile.
