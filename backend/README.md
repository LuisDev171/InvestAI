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
