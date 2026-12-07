---
applyTo: "**"
---

# Engenharia de Testes

Use ao escrever testes unitários, de integração ou E2E para novas funcionalidades ou ao corrigir bugs.

## Fluxo

1. **Mapear Cenários Ocultos**: Além do "caminho feliz", listar explicitamente: fluxos de erro, timeouts, dados nulos/indefinidos, limites máximos/mínimos (boundary values).
2. **Definir Mocks Inteligentes**: Isolar dependências externas (APIs, DBs, relógios) de forma determinística, simulando falhas (rede caiu, banco retornou 500).
3. **Garantir Isolamento**: Cada teste limpa seu próprio estado (teardown) e não interfere nos seguintes.
4. **Implementar Asserções Precisas**: Não testar apenas se "não deu erro". Verificar o payload exato, mensagens de exceção e side-effects.

## Pirâmide de Testes

- **Unitários:** lógica de domínio pura, funções sem side-effects, validações. A maioria dos testes deve ser aqui. Rápidos, baratos, determinísticos.
- **Integração:** I/O real (banco, file system, HTTP interno). Menos testes, mais valor por teste.
- **E2E:** fluxos críticos de negócio do ponto de vista do usuário. Poucos, caros, só para o que não pode quebrar silenciosamente.
- **Regra de ouro:** se um teste unitário obriga um mock de 5+ dependências, é um teste de integração disfarçado — promova-o.

## TDD para Correção de Bugs (Obrigatório)

Ao corrigir qualquer bug não-trivial, seguir esta ordem estrita — **nunca inverter**:

1. **Escreva o teste que FALHA primeiro**, reproduzindo o bug no menor contexto possível. Confirme que ele falha **antes** de qualquer mudança no código de produção.
2. **Escreva o mínimo de código** para fazer o teste passar.
3. **Refatore** se necessário, mantendo o teste verde.

> Jamais escreva um teste de regressão *após* já ter corrigido o código — você nunca saberá se o teste teria detectado o bug.

## Mutation Testing (para lógica crítica)

Para lógica de negócio crítica (cálculos financeiros, permissões, validações de contrato): cobertura de linhas de 100% com testes que passam mesmo com mutações é **cobertura falsa**.
- Ferramentas: **Stryker** (JavaScript/TypeScript), **mutmut** (Python), **PIT** (Java).
- Mencionar ao usuário quando a lógica testada é candidata a mutation testing.

## Testes de contrato (APIs entre serviços)

- Definir e versionar o contrato do consumidor antes de escrever o provider.
- Quando o contrato mudar, ambos os lados devem ser atualizados antes de merge.

## Checklist rápido

- [ ] Os testes cobrem entradas inválidas, vazias ou maliciosas (Edge Cases e Negative Paths)?
- [ ] O comportamento de erro (Exceptions/Rejects) está sendo testado?
- [ ] Mocks e Stubs estão restaurando seus estados após cada teste?
- [ ] Nomes dos testes explicam claramente [Contexto] + [Ação] + [Resultado Esperado]?

## O que evitar

- Testes frágeis que testam detalhes de implementação em vez de comportamento.
- Mocks vazios que sempre retornam sucesso absoluto.
- Contar cobertura de linhas de boilerplate como progresso real.
