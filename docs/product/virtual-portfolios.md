# Carteiras virtuais e watchlists

## Escopo

Este módulo mantém carteiras e operações inteiramente simuladas. Não movimenta dinheiro, não envia ordens a corretoras e não representa recomendação de investimento.

## Endpoints autenticados

- `GET/POST /api/v1/portfolios`: listar e criar carteiras do usuário.
- `GET /api/v1/portfolios/{id}`: consultar somente a carteira própria.
- `POST /api/v1/portfolios/{id}/deactivate`: desativar sem apagar o histórico.
- `POST /api/v1/portfolios/{id}/transactions`: registrar operação simulada BUY/SELL.
- `GET /api/v1/portfolios/{id}/transactions`: histórico próprio.
- `GET /api/v1/portfolios/{id}/positions`: quantidades líquidas e fluxo de caixa líquido por ativo.
- `GET/POST /api/v1/watchlist` e `DELETE /api/v1/watchlist/{asset_id}`.

Cada operação exige uma chave de idempotência única por usuário. Repetir a mesma chave com o mesmo conteúdo retorna o registro existente; reutilizá-la com dados diferentes retorna conflito. Vendas não podem exceder o saldo simulado. Em PostgreSQL, o registro da carteira é bloqueado durante a validação e gravação para serializar operações concorrentes.

## Isolamento

Todos os recursos pessoais têm `user_id NOT NULL`. Consultas sempre filtram pelo usuário autenticado. A tabela de operações também usa uma FK composta (`portfolio_id`, `user_id`) para impedir que uma operação associe carteira de outro proprietário. Chaves únicas impedem duplicatas na watchlist e repetição de idempotência.

## Limites atuais

- A cotação e o preço informados na operação são dados de simulação; ainda não há atualização automática de preços nem cálculo de valor de mercado.
- `net_cash_flow` é o valor líquido de compras menos vendas pelo preço registrado; não é preço atual, retorno, lucro ou custo médio fiscal.
- Não existe integração com corretoras, custódia, dinheiro real ou API financeira externa.
- A desativação preserva o histórico e impede novas operações; não há exclusão de carteira pela API.
