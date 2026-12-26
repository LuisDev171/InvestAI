# InvestAI Backend

API FastAPI do InvestAI. O backend permanece em desenvolvimento e não deve ser exposto publicamente sem autenticação, autorização, controles de abuso e revisão de segurança.

## Dados de mercado e proveniência

- `POST /api/v1/market-data/quotes` registra observações históricas com ativo, fonte, data de referência, moeda, unidade, frequência e status.
- `GET /api/v1/market-data/quotes` consulta observações com filtros e paginação.
- `POST /api/v1/market-data/ingestions/mock` executa ingestão demonstrativa a partir do provedor determinístico interno.

O provedor MOCK gera valores fictícios e determinísticos. Esses valores não representam cotações reais e não devem ser usados para decisões financeiras. A ingestão automática só aceita fontes cadastradas com `provider_type=MOCK`; `base_url` não é acessada. Nenhuma requisição HTTP externa é executada nesta etapa.

## Transporte seguro de provedores — implementado, ainda não habilitado para ingestão

O módulo `app.security.provider_endpoint` faz o preflight de HTTPS, porta 443, hostname em allowlist exata e DNS exclusivamente global. A allowlist futura é configurada por `INVESTAI_ALLOWED_PROVIDER_HOSTS`, separada por vírgulas e vazia por padrão.

O módulo `app.integrations.market_data.safe_transport.SafeProviderTransport` implementa GET HTTPS com conexão direta a um dos IPs retornados pelo preflight. O hostname original é preservado no SNI TLS e no cabeçalho Host, enquanto a conexão TCP usa o IP validado; isso fecha a janela de DNS rebinding entre preflight e conexão. A validação de certificado TLS padrão permanece ativa.

Controles implementados:
- Sem redirecionamentos (qualquer 3xx é rejeitado).
- Sem proxy ambiental, cookies, compressão ou transferência chunked.
- Prazo máximo de DNS (2 s), com no máximo quatro consultas bloqueadas simultâneas no processo; consultas que excedem o prazo não criam threads ilimitadas.
- Orçamento global de conexão TCP + handshake TLS compartilhado por todos os IPs resolvidos (3 s por padrão), sem reiniciar o prazo a cada endereço.
- Prazo absoluto para a resposta HTTP completa (mitiga slowloris por envio fragmentado).
- Limite configurável de resposta (com teto absoluto de 10 MB) e de cabeçalhos (teto absoluto de 64 KiB), além do limite de 16 KiB para cabeçalhos de saída.
- Content-Length único e obrigatório; corpo truncado é rejeitado.
- Content-Type JSON obrigatório, UTF-8 e parsing JSON.
- JSON estrito: rejeita constantes não padronizadas (NaN/Infinity) e chaves duplicadas.
- Validação opcional do payload com modelo Pydantic.
- Caminho relativo à origem e cabeçalhos protegidos contra CRLF/injeção.
- Tentativa de até 16 IPs globais já validados, sem nova resolução DNS durante a conexão; o orçamento de conexão é compartilhado entre as tentativas.
- DNS e conexão reais usam os resolvedores/conectores do sistema; os pontos de substituição usados pelos testes são privados e não fazem parte da API pública do construtor.
- Testes de integração TLS com servidor HTTPS local controlado, certificado de teste efêmero e verificação de hostname; não há egress público nesses testes.

Limitações deliberadas: apenas GET; apenas respostas JSON com Content-Length; respostas chunked/comprimidas são recusadas; não há retry automático, cache, rate limiting, circuit breaker nem leitura de credenciais. O transporte ainda não aceita credenciais gerenciadas: cabeçalhos sensíveis não devem ser passados até existir integração com um gestor de segredos. A implantação exige política de egress/firewall externa ao processo, controles de autenticação/autorização na API, observabilidade e revisão de compatibilidade/termos do provedor. Esses controles dependem do ambiente de implantação e permanecem bloqueadores para produção.

**A camada de transporte não está conectada ao fluxo de ingestão.** Nenhum adaptador financeiro real foi adicionado; a ingestão segue restrita a MOCK até uma etapa explícita posterior, com testes e revisão.

A camada de qualidade rejeita valores inválidos, datas futuras, moedas divergentes e duplicatas no lote; observações antigas recebem status `STALE`. Dados aceitos permanecem `UNVERIFIED` até existir um processo independente de validação. O produto diferencia histórico, simulação e projeção hipotética e não promete retorno nem fornece recomendação personalizada de compra/venda.
