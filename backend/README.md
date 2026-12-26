# InvestAI Backend

API FastAPI do InvestAI. O backend permanece em desenvolvimento e não deve ser exposto publicamente sem autenticação, autorização, controles de abuso e revisão de segurança.

## Dados de mercado e proveniência

- `POST /api/v1/market-data/quotes` registra observações históricas com ativo, fonte, data de referência, moeda, unidade, frequência e status.
- `GET /api/v1/market-data/quotes` consulta observações com filtros e paginação.
- `POST /api/v1/market-data/ingestions/mock` executa ingestão demonstrativa a partir do provedor determinístico interno.

O provedor MOCK gera valores fictícios e determinísticos. Esses valores não representam cotações reais e não devem ser usados para decisões financeiras. A ingestão automática só aceita fontes cadastradas com `provider_type=MOCK`; `base_url` não é acessada. Nenhuma requisição HTTP externa é executada nesta etapa.

## Política preliminar de endpoints de provedores

O módulo `app.security.provider_endpoint` implementa uma validação preliminar que exige HTTPS, porta 443, ausência de credenciais/query/fragmento, hostname em allowlist exata e respostas DNS exclusivamente com IPs globalmente roteáveis. A allowlist futura é configurada por `INVESTAI_ALLOWED_PROVIDER_HOSTS`, separando hosts por vírgula; vazia por padrão significa nenhum host aprovado.

**Esta validação é apenas preflight e não habilita chamadas HTTP.** DNS pode mudar entre a validação e a conexão (DNS rebinding). Antes de um adaptador real, o transporte deverá conectar ao IP validado mantendo Host/SNI/TLS corretos, revalidar/redirecionamentos desabilitados, aplicar timeout e limite de bytes, validar content-type/schema, rate limit, circuit breaker e controles de saída de rede. Também será necessária revisão dos termos e da licença da API escolhida.

A camada de qualidade rejeita valores inválidos, datas futuras, moedas divergentes e duplicatas no lote; observações antigas recebem status `STALE`. Dados aceitos permanecem `UNVERIFIED` até existir um processo independente de validação. Duplicatas já persistidas são contabilizadas separadamente, permitindo reexecutar a ingestão sem duplicar registros.

O produto diferencia histórico, simulação e projeção hipotética. Cada dado deve carregar fonte, data de referência, unidade, periodicidade e proveniência. Não há promessa de retorno nem recomendação personalizada de compra/venda.
