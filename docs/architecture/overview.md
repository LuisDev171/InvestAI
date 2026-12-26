# InvestAI — visão de arquitetura

## Estado atual

O InvestAI é uma plataforma educativa de análise, comparação e simulação financeira. O backend usa FastAPI, SQLAlchemy e Alembic; o frontend usa React, TypeScript e Vite; PostgreSQL é o banco principal e Redis é infraestrutura auxiliar, nunca fonte oficial de dados financeiros.

## Catálogo e proveniência

O catálogo de ativos e o registro de fontes de dados estão implementados. Observações históricas são armazenadas em `market_quotes`, com vínculo obrigatório ao ativo e à fonte, data de referência, valor decimal, moeda, unidade, frequência, status e horário de coleta. A migração `0002_market_quotes` cria a estrutura e a restrição de unicidade da observação.

## Integração e ingestão — fase 3

Existe um contrato `MarketDataProvider` e um provedor `MockMarketDataProvider` determinístico, sem chamadas externas. A rota `POST /api/v1/market-data/ingestions/mock` executa ingestão controlada somente para fontes `MOCK`, normaliza metadados, valida moeda/data/valor, rejeita duplicatas no lote, marca dados antigos como `STALE` e mantém os demais como `UNVERIFIED`. Duplicatas já persistidas são contadas sem interromper o lote.

**Os preços do provedor MOCK são fictícios. Não são dados de mercado, previsões nem recomendações.** Nenhum endpoint externo é chamado e o campo `base_url` do registro de fontes não é utilizado para fazer requisições.

## Próximas proteções obrigatórias

Antes de qualquer provedor HTTP real: escolher API oficial/licenciada e verificar termos; implementar allowlist de hosts, resolução e validação de todos os IPs, bloqueio de loopback/privados/link-local, proteção contra DNS rebinding, redirects desabilitados, timeout, limite de bytes, validação de content-type/schema, rate limit, circuit breaker e egress control. Autenticação e autorização também são pré-requisitos para exposição fora do ambiente de desenvolvimento.

## Limites do produto

Histórico, simulação e projeção hipotética devem ser identificados separadamente. Cada dado deve carregar fonte, data de referência, unidade, periodicidade e proveniência. O produto não promete retorno e não deve gerar recomendações personalizadas de compra/venda sem avaliação regulatória e profissional adequada.
