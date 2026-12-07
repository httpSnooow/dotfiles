---
applyTo: "**"
---

# Observabilidade e Telemetria

Use ao implementar: endpoints novos, workers assíncronos/filas/jobs, integrações com serviços externos (pagamento, email, SMS, storage), processamento de dados de negócio, ou qualquer fluxo que precise de diagnóstico em produção sem acesso ao terminal.

**Se não é observável, não está pronto para produção.**

**Não aplicar** em: scripts one-off, seeds de dev, protótipos descartáveis.

## Os 3 Pilares (OpenTelemetry — padrão CNCF)

### Pilar 1 — Logs Estruturados (não texto livre)

Logs de produção devem ser JSON estruturado — nunca strings interpoladas soltas.

```
// NÃO — log de texto livre
console.log(`Usuário ${user.email} fez login às ${new Date()}`);

// SIM — estruturado, filtrável, sem PII
logger.info('user.login.success', {
  userId: user.id,          // ID opaco, nunca email ou nome
  traceId: span.traceId,
  durationMs: Date.now() - startTime,
  service: 'auth-service',
});
```

**Campos obrigatórios:** `timestamp` (ISO 8601), `level`, `service`, `traceId`, `message` (chave de evento, ex: `payment.charge.failed`).

**Proibido:** email, CPF, token, senha, número de cartão, stack trace exposto ao cliente.

### Pilar 2 — Métricas (RED Method + Business Metrics)

Para cada serviço/endpoint, definir métricas usando o **Método RED**:
- **Rate:** requisições por segundo `http_requests_total{method, path, status}`
- **Errors:** taxa de erros `http_errors_total{method, path, status}`
- **Duration:** latência (p50, p95, p99) `http_request_duration_ms{path, quantile}`

**Business Metrics (obrigatórias para fluxos críticos):**
Métricas de infra não substituem métricas de domínio. Adicionar counters de negócio:
- `payments_processed_total{status, method}`
- `orders_created_total{channel, plan}`
- `auth_login_total{method, status}`

**Regra de ouro:** se a métrica HTTP cair para zero, você não consegue distinguir "ninguém está comprando" de "o endpoint retorna 200 mas sem processar". Business metrics resolvem isso.

### Pilar 3 — Distributed Tracing (OpenTelemetry Spans)

Em qualquer chamada que cruza um boundary (serviço → banco, serviço → API externa):

```javascript
const span = tracer.startSpan('stripe.charges.create', {
  attributes: { 'payment.amount': amount, 'payment.currency': currency }
});
try {
  const charge = await stripe.charges.create({ amount, currency });
  span.setStatus({ code: SpanStatusCode.OK });
  return charge;
} catch (err) {
  span.setStatus({ code: SpanStatusCode.ERROR, message: err.message });
  span.recordException(err);
  throw err;
} finally {
  span.end();
}
```

**Nomenclatura de spans:** usar `recurso.operação` em snake_case. Ex: `db.query.find_user`, `stripe.charge.create`, `s3.upload.profile_image`.

**Context Propagation:** propagar trace context entre serviços usando W3C TraceContext (`traceparent` header).

## Checklist rápido

- [ ] O novo endpoint tem métricas RED (Rate, Errors, Duration)?
- [ ] Operações críticas têm counters de domínio (além das métricas de infra)?
- [ ] Logs de produção são estruturados (JSON) com traceId?
- [ ] Chamadas a serviços externos têm spans com nome descritivo?
- [ ] Erros em integrações externas são capturados no span com status de erro?
- [ ] Nenhum dado sensível em atributos de trace ou campos de log?
- [ ] O trace context é propagado para serviços downstream?

## O que evitar

- `console.log("passou aqui")` como substituto de trace.
- Depender apenas de métricas de infraestrutura.
- Spans sem nome descritivo.
- Logar objetos completos de request/response sem redaction.
- Labels com cardinalidade alta (ex: `userId` como label Prometheus — explode o cardinality).
