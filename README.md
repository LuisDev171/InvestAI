# InvestAI

**Plataforma educacional de análise, comparação e simulação financeira.** Projeto de engenharia de software com foco em transparência dos dados, rastreabilidade e segurança.

[![CI](https://github.com/LuisDev171/InvestAI/actions/workflows/ci.yml/badge.svg)](https://github.com/LuisDev171/InvestAI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Direitos](https://img.shields.io/badge/direitos-reservados-lightgrey)

![Página de apresentação do InvestAI](docs/img/vitrine-topo.jpg)

> **Aviso.** O InvestAI é um projeto educacional e informativo. Simulações são hipóteses matemáticas, não previsões nem garantias de retorno. O produto não é recomendação individual de compra ou venda de ativos. Os preços do provedor de dados atual são **fictícios** (MOCK).

## Estado do projeto

Em desenvolvimento. **Não está pronto para produção** (veja [o que falta](#o-que-ainda-falta)).

| Área | Situação |
| --- | --- |
| Catálogo de ativos (CRUD, filtros, desativação) | Pronto |
| Registro de fontes de dados com proveniência | Pronto |
| Cotações históricas (fonte, data, unidade, status de qualidade) | Pronto |
| Ingestão de dados (provedor MOCK determinístico) | Pronto |
| Cadastro e login (JWT de acesso, refresh em cookie HttpOnly, CSRF) | Pronto |
| Carteiras virtuais, operações simuladas, posições e watchlist | Pronto |
| Observabilidade (logs JSON, métricas Prometheus, alertas) | Pronto |
| Backup e restauração do PostgreSQL com teste automatizado | Pronto |
| Simulador de cenários com memória de cálculo | Planejado |
| Provedor de dados reais | Planejado (depende de API licenciada) |
| Assistente de IA baseado em dados identificados | Planejado |

## Arquitetura

Monólito modular:

- **Frontend:** React, TypeScript e Vite.
- **Backend:** FastAPI, Pydantic, SQLAlchemy e Alembic (4 migrações), organizado por módulos (`assets`, `auth`, `data_sources`, `market_data`, `portfolios`).
- **Banco:** PostgreSQL. **Redis** guarda apenas estado auxiliar (limite de tentativas de login e circuit breaker), nunca dados financeiros oficiais.
- **Infra:** Docker Compose (desenvolvimento e staging), Prometheus, Alertmanager e GitHub Actions.

Detalhes em [`docs/architecture/overview.md`](docs/architecture/overview.md).

## Segurança

- Senhas com hash Argon2id, tokens de acesso de curta duração e **refresh token em cookie HttpOnly** ([ADR-0001](docs/security/adr-0001-httponly-refresh-cookie.md)).
- Proteção **CSRF** e **limite de tentativas de login** compartilhado via Redis, por conta e por IP.
- Camada de transporte para provedores externos que bloqueia hosts fora da lista permitida, IPs privados e loopback, redirecionamentos, respostas grandes demais e DNS rebinding (`safe_transport`, com testes).
- Rate limit e **circuit breaker** por provedor, que falham fechados quando o Redis está indisponível.
- Logs estruturados sem query string, cabeçalhos ou corpo das requisições.

Documentos: [identidade e acesso](docs/security/identity-and-access.md), [baseline do frontend](docs/security/frontend-security-baseline.md), [transporte de provedores](docs/security/provider-transport-operations.md).

## Testes

- Mais de 150 testes no backend (`pytest`), incluindo concorrência e atomicidade em PostgreSQL real.
- Teste ponta a ponta do frontend (`frontend/e2e`).
- Teste de backup e restauração do banco.
- CI com build do frontend e `npm audit`.

## Executar localmente

Requisitos: Python 3.12, Node.js LTS, Docker com Docker Compose e Git.

```bash
git clone https://github.com/LuisDev171/InvestAI.git
cd InvestAI
cp .env.example .env          # no Windows (PowerShell): Copy-Item .env.example .env
docker compose up -d          # PostgreSQL, Redis e serviços de apoio
```

Backend:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate     # no Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend, em outro terminal:

```bash
cd frontend
npm ci
npm run dev
```

| Serviço | Endereço |
| --- | --- |
| API | http://localhost:8000 |
| Documentação OpenAPI | http://localhost:8000/docs |
| Liveness | http://localhost:8000/health |
| Readiness (Redis e PostgreSQL) | http://localhost:8000/ready |
| Métricas Prometheus (restrinja à rede interna) | http://localhost:8000/metrics |
| Frontend | http://localhost:5173 |

Verificações:

```bash
cd backend && pytest -q
cd frontend && npm ci && npm run build && npm audit --audit-level=moderate
```

## O que ainda falta

- Provedor de dados financeiros real (e a política de egress/firewall que ele exige).
- Gestor de segredos e tracing distribuído.
- Simulador de cenários e assistente de IA.
- Revisão externa de segurança.
- Demonstração online do frontend operacional.

A [página de apresentação](showcase/README.md) é estática e usa dados ilustrativos.

## Direitos de uso

Copyright (c) 2026 Luis Dev (LuisDev171). Todos os direitos reservados. O código está público para consulta e avaliação técnica. Uso, cópia, modificação ou distribuição, inclusive comercial, dependem de autorização do autor.

Contato: WhatsApp (12) 99249-8702 · Instagram @luisrlq171
