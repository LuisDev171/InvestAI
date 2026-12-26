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

## Arquitetura inicial

O projeto começa como um **monólito modular** para reduzir a complexidade operacional sem comprometer a evolução futura.

- `frontend/`: React, TypeScript e Vite.
- `backend/`: Python, FastAPI e Pydantic.
- `docs/`: arquitetura, decisões e documentação funcional.
- `infrastructure/`: recursos locais e de implantação.
- `.github/workflows/`: automações de qualidade.

PostgreSQL será o banco relacional principal e Redis ficará reservado para cache e processamento assíncrono nas próximas etapas.

## Requisitos

- Python 3.11 ou superior (recomendado Python 3.12).
- Node.js LTS e npm.
- Docker Desktop com Docker Compose.
- Git.

## Executar localmente

### 1. Clonar e configurar variáveis

```bash
git clone https://github.com/LuisDev171/InvestAI.git
cd LuisDev171-InvestAI
cp .env.example .env
```

No Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

### 2. Iniciar infraestrutura

```bash
docker compose up -d
```

### 3. Backend

```bash
cd backend
python -m venv .venv
```

Windows PowerShell: `\.venv\Scripts\Activate.ps1`

macOS/Linux: `source .venv/bin/activate`

```bash
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

- API: http://localhost:8000
- OpenAPI: http://localhost:8000/docs
- Health check: http://localhost:8000/health

### 4. Frontend

Em outro terminal:

```bash
cd frontend
npm ci
npm run dev
```

Frontend: http://localhost:5173

## Testes

Backend: `cd backend && pytest -q`

Frontend: `cd frontend && npm ci && npm run build`

## Princípios de engenharia

1. Dados financeiros sempre devem carregar fonte e data de referência.
2. Dados simulados nunca podem ser apresentados como dados reais.
3. Cálculos financeiros devem ser determinísticos, documentados e testados.
4. A IA explica dados validados; ela não inventa preços, taxas ou retornos.
5. Toda autorização é verificada no backend.
6. Segredos nunca devem ser commitados.
7. Cada módulo deve ter responsabilidade explícita.

## Status

**Etapas 1 e 2 — Fundação e API de ativos:** implementadas e validadas pela CI. O projeto ainda está em desenvolvimento e não está pronto para produção.

Veja `docs/architecture/overview.md` para as decisões arquiteturais iniciais.
