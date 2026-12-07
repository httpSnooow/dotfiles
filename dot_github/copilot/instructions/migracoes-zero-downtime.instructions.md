---
applyTo: "**"
---

# Migrações Zero Downtime — Expand and Contract

Use ao gerar qualquer migration de banco de dados (SQL, Prisma, Alembic, Flyway, ActiveRecord) que altere o schema de tabelas com dados de produção ou em sistemas sem janela de manutenção.

**Não aplicar** para: bancos de desenvolvimento local, seeds descartáveis, tabelas criadas no mesmo sprint sem dados de produção.

## Proibições absolutas (nunca gerar sem sinalizar explicitamente)

| Operação perigosa | Risco | Alternativa segura |
|---|---|---|
| `DROP COLUMN` direto | Quebra código que ainda referencia a coluna | Expand and Contract (3 deploys) |
| `ALTER COLUMN ... NOT NULL` sem default | Trava a tabela se tiver linhas existentes | Adicionar default primeiro |
| `RENAME COLUMN` | Quebra código e queries com o nome antigo | Expand and Contract (3 deploys) |
| `ALTER TABLE ADD COLUMN NOT NULL` sem default | Falha em tabelas populadas | Adicionar nullable primeiro, backfill, depois constraint |
| `DROP TABLE` direta | Dados perdidos | Rename + período de quarentena |
| `CREATE INDEX` (sem CONCURRENTLY) | Trava writes durante criação | `CREATE INDEX CONCURRENTLY` |

## O Padrão Expand and Contract (obrigatório para renomear ou remover)

Qualquer renomeação ou remoção segura requer **3 deploys independentes** — nunca 1.

**Deploy 1 — Expand:** adicionar coluna nova, manter a antiga. Código escreve nas duas, lê da antiga.

**Deploy 2 — Migrate + Swap:** backfill da coluna nova com dados da antiga. Código passa a ler da nova.

**Deploy 3 — Contract:** remover a coluna antiga (rollback não é mais possível após este deploy).

## Criação de Índices Segura

```sql
-- NÃO — bloqueia writes durante a criação
CREATE INDEX idx_pedidos_userId ON pedidos(userId);

-- SIM — não bloqueia, pode rodar em produção
CREATE INDEX CONCURRENTLY idx_pedidos_userId ON pedidos(userId);
```

`CONCURRENTLY` não pode rodar dentro de uma transaction block. Executar como statement isolado.

## Adicionando Constraints NOT NULL com Segurança

```sql
-- 3 passos seguros
-- 1: Adicionar com default
ALTER TABLE pedidos ADD COLUMN status VARCHAR(20) DEFAULT 'pending';
-- 2: Backfill
UPDATE pedidos SET status = 'pending' WHERE status IS NULL;
-- 3: Adicionar constraint NOT NULL
ALTER TABLE pedidos ALTER COLUMN status SET NOT NULL;
```

## Migrations Reversíveis (down obrigatório)

Toda migration deve ter um `down()` definido e testado.
Exceção: `DROP COLUMN` no Deploy 3 do Expand and Contract não tem down seguro. Documentar e exigir aprovação.

## Checklist rápido

- [ ] A migration é reversível (`down()` definido e testado)?
- [ ] Adição de coluna `NOT NULL` tem um `DEFAULT` definido para linhas existentes?
- [ ] Criação de índice usa `CREATE INDEX CONCURRENTLY`?
- [ ] `RENAME COLUMN` ou `DROP COLUMN` em tabelas com dados segue o Expand and Contract (3 deploys)?
- [ ] Backfills de volume grande são feitos em chunks (nunca `UPDATE` em toda a tabela de uma vez)?

## O que evitar

- `DROP COLUMN` como primeiro passo — sempre o último.
- `RENAME COLUMN` direta — incompatível com rollback de código.
- Executar migration de schema e deploy de código simultaneamente — sempre migrar primeiro.
