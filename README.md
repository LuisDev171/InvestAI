# InvestAI

**Investment Intelligence Platform** — plataforma de análise, comparação e simulação financeira.

> O InvestAI é um projeto de software para fins educacionais e informativos. Simulações são hipóteses matemáticas, não previsões nem garantias de retorno. O produto não deve ser tratado como recomendação individual de compra ou venda de ativos.

## Visão do produto

- Dashboard de indicadores e acompanhamento;
- catálogo de classes e produtos financeiros;
- comparação transparente de características, custos, liquidez e riscos;
- simulador de cenários com memória de cálculo;
- carteiras informadas pelo usuário e carteiras hipotéticas;
- relatórios rastreáveis;
- assistente de IA fundamentado em dados identificados.

## Arquitetura

Monólito modular com React/TypeScript/Vite, FastAPI/Pydantic, PostgreSQL e Redis. Redis fornece o estado compartilhado do rate limiter e circuit breaker de provedores. A camada de proteção ainda não está conectada a nenhum provedor financeiro real.

## Requisitos

- Python 3.12 recomendado;
- Node.js LTS e npm;
- Docker Desktop com Docker Compose;
- Git.

## Executar localmente

```powershell
git clone https://github.com/LuisDev171/InvestAI.git
cd InvestAI
Copy-Item .env.example .env
docker compose up -d
```

Backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Frontend em outro terminal:

```powershell
cd frontend
npm ci
npm run dev
```

- API: http://localhost:8000
- OpenAPI: http://localhost:8000/docs
- Liveness: http://localhost:8000/health
- Readiness (inclui Redis e PostgreSQL): http://localhost:8000/ready
- Métricas Prometheus (restrinja à rede interna): http://localhost:8000/metrics
- Frontend: http://localhost:5173

## Verificações

```powershell
cd backend
pytest -q
```

```powershell
cd frontend
npm ci
npm run build
npm audit --audit-level=moderate
```

## Segurança e estado

- O endpoint `/health` verifica apenas se o processo responde.
- O endpoint `/ready` verifica Redis e PostgreSQL (`SELECT 1`); retorna 503 quando uma dependência falha.
- Logs HTTP estruturados em JSON incluem request ID, rota, status e duração; query strings, cabeçalhos e corpos não são registrados.
- O endpoint `/metrics` expõe métricas Prometheus de contagem e duração HTTP; mantenha-o restrito à rede interna.
- Detalhes operacionais: [Observabilidade](docs/operations/observability.md) e [Testes de resiliência](docs/operations/resilience-testing.md).
- A dependência `get_provider_resilience` entrega a proteção Redis-backed aos módulos internos; sem lifespan/configuração, retorna 503.
- O guard usa Redis compartilhado e falha fechado quando não consegue avaliar as políticas.
- A aplicação não chama APIs financeiras externas. O MOCK permanece como única fonte de ingestão habilitada.
- Egress/firewall, gestor de segredos, autenticação/autorização, tracing distribuído, exporters de infraestrutura e revisão externa continuam pendentes.
- O projeto não está pronto para produção.
