# Backend

## Dependências e execução

Na pasta `backend`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Configure `.env` na raiz do projeto e inicie PostgreSQL pelo Docker Compose.

## Migrações

Com o ambiente virtual ativo e estando dentro de `backend`:

```powershell
alembic upgrade head
alembic current
```

Para criar uma nova revisão após alterar os modelos:

```powershell
alembic revision --autogenerate -m "describe the schema change"
```

Revise sempre o arquivo de migração gerado antes de aplicá-lo. Para voltar uma revisão:

```powershell
alembic downgrade -1
```

## API e testes

```powershell
uvicorn app.main:app --reload
pytest -q
```

A rota `GET /health` verifica a disponibilidade básica da API. A conexão com o banco é inicializada pela camada `app.database` e deve ser injetada nas rotas via `get_db`.

### Catálogo de ativos

A API de catálogo está disponível sob o prefixo `/api/v1`:

| Método | Rota | Descrição |
| --- | --- | --- |
| GET | `/api/v1/assets` | Lista ativos ativos, com filtros e paginação. |
| GET | `/api/v1/assets/{asset_id}` | Consulta um ativo ativo pelo identificador. |
| POST | `/api/v1/assets` | Cadastra um ativo. |
| PATCH | `/api/v1/assets/{asset_id}` | Atualiza parcialmente os campos informados. |
| DELETE | `/api/v1/assets/{asset_id}` | Desativa o ativo sem apagar o histórico. |

Filtros da listagem: `ticker`, `asset_class`, `market`, `q` (busca por ticker ou nome), `limit` (1–100), `offset` e `include_inactive` (padrão `false`). O catálogo normaliza códigos para maiúsculas, rejeita fontes de dados inexistentes/inativas e responde com HTTP 409 somente quando a constraint de unicidade de ticker e mercado é violada. Outros erros de integridade não são mascarados como duplicidade.

A suíte usa SQLite isolado para testes rápidos de contrato e PostgreSQL na CI para validar migrações, constraints e o fluxo HTTP de criação, atualização parcial e desativação. A documentação OpenAPI pode ser consultada em `/docs` com a API em execução.

## Estado de segurança

O catálogo atual é uma etapa de desenvolvimento. A API ainda não possui autenticação ou autorização; portanto, não deve ser exposta a uma rede pública nem usada com dados pessoais ou financeiros reais. Antes de qualquer exposição, implemente autenticação, autorização por função/usuário, controles de abuso, configuração CORS restritiva, gestão de segredos e auditoria de acesso. Não use o servidor de desenvolvimento como implantação de produção.


## Registro de fontes de dados — Fase 3 (primeiro incremento)

A API disponibiliza `/api/v1/data-sources` para cadastrar, consultar, listar, atualizar parcialmente e desativar fontes de dados. O cadastro guarda apenas metadados do provedor; credenciais e chaves de API não devem ser armazenadas nesse recurso.

- `GET /api/v1/data-sources`: lista fontes ativas; `include_inactive=true` é reservado ao ambiente de desenvolvimento até existir autorização.
- `GET /api/v1/data-sources/{id}`: consulta uma fonte.
- `POST /api/v1/data-sources`: cadastra metadados.
- `PATCH /api/v1/data-sources/{id}`: atualiza metadados.
- `DELETE /api/v1/data-sources/{id}`: desativa sem apagar histórico.

URLs base informadas devem usar HTTPS e não podem apontar para nomes/endereços locais conhecidos. Essa validação não substitui uma allowlist e proteção contra DNS rebinding/SSRF; ainda não existe cliente HTTP que busque URLs cadastradas. A API permanece dev-only e sem autenticação.


## Histórico financeiro — Fase 3 (segundo incremento)

A tabela `market_quotes` armazena observações históricas com `Decimal/Numeric(24,10)`, ativo, fonte obrigatória, data de referência, moeda, unidade, frequência, estado de qualidade, identificador externo, símbolo do provedor e instante de coleta. A combinação ativo/fonte/data/frequência/unidade é única para impedir duplicação da mesma observação dentro da fonte.

Endpoints iniciais:
- `POST /api/v1/market-data/quotes`: registra uma observação histórica já obtida por uma fonte confiável.
- `GET /api/v1/market-data/quotes`: consulta observações, com filtros por ativo ou fonte e paginação.

O serviço rejeita ativos/fontes inativos, moeda divergente e valores não positivos. O status padrão é `UNVERIFIED`; nenhum registro é considerado verificado automaticamente. Ainda não há coleta automática nem provedor externo conectado. A ingestão real depende de um provedor oficial/licenciado, validação de termos e implementação de controles de rede/SSRF.
