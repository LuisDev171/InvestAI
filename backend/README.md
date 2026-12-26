# InvestAI Backend

API FastAPI do InvestAI. O backend permanece em desenvolvimento e não deve ser exposto publicamente sem autenticação, autorização, controles de abuso e revisão de segurança.

## Dados de mercado e proveniência

- `POST /api/v1/market-data/quotes` registra observações históricas com ativo, fonte, data de referência, moeda, unidade, frequência e status.
- `GET /api/v1/market-data/quotes` consulta observações com filtros e paginação.
- `POST /api/v1/market-data/ingestions/mock` executa ingestão demonstrativa a partir do provedor determinístico interno.

Exemplo de ingestão mock:

```json
{
  "asset_id": 1,
  "data_source_id": 1,
  "symbol": "PETR4",
  "start_date": "2026-12-21",
  "end_date": "2026-12-26"
}
```

O provedor MOCK gera valores fictícios e determinísticos. Esses valores não representam cotações reais e não devem ser usados para decisões financeiras. A ingestão automática só aceita fontes cadastradas com `provider_type=MOCK`; `base_url` não é acessada. Nenhuma requisição HTTP externa é executada nesta etapa.

A camada de qualidade rejeita valores inválidos, datas futuras, moedas divergentes e duplicatas no lote; observações antigas recebem status `STALE`. Dados aceitos permanecem `UNVERIFIED` até existir um processo independente de validação. Duplicatas já existentes são contabilizadas separadamente, permitindo reexecutar a ingestão sem duplicar registros.

Provedores reais exigirão API oficial/licenciada, revisão de termos, allowlist, validação de DNS/IP, bloqueio de redes privadas e loopback, redirects desabilitados, timeouts, limites de resposta e controles de saída de rede para mitigar SSRF.
