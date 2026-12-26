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
