# Testes de recuperação e resiliência

## Readiness

- `GET /health` é liveness e não depende dos bancos.
- `GET /ready` exige ping do Redis e `SELECT 1` no PostgreSQL.
- Cada verificação roda em threadpool para não bloquear o event loop.
- Falha ou timeout de qualquer dependência resulta em HTTP 503 e identifica apenas o nome da dependência, sem expor detalhes internos.
- A readiness não executa migrações nem tenta reiniciar serviços automaticamente.

## Circuit breaker e rate limiter

Os controles Redis-backed são atômicos via scripts Lua e compartilhados entre processos. As regras atuais são:

- Falha do Redis ao avaliar ou registrar a política bloqueia a chamada (fail closed).
- Circuito aberto bloqueia novas permissões até o período de reset.
- Em half-open, apenas uma requisição recebe lease de sondagem.
- Resultado atrasado de uma chamada anterior não fecha um circuito que já abriu.
- O token bucket limita a taxa entre instâncias.

## Cenários automatizados

A CI executa testes com PostgreSQL e Redis reais como serviços efêmeros, além de falhas simuladas para não depender de desligar os serviços do runner:

- PostgreSQL inacessível durante readiness e recuperação quando volta.
- Redis ausente ou indisponível durante readiness.
- Redis indisponível para operações de proteção: chamada negada por fail closed.
- Abertura do circuito após o limite de falhas.
- Sondagem half-open única sob concorrência.
- Reabertura após falha da sondagem e fechamento após sucesso.
- Resultado antigo não fecha circuito aberto.
- Rate limiter compartilhado e concorrência.
- Estado Redis corrompido falha fechado.

## Limitações

Os testes de indisponibilidade de dependências simulam erros de conexão no processo de teste; eles não substituem chaos testing de infraestrutura com containers realmente interrompidos, perda de rede, partição, failover ou latência prolongada. Não existe política automática de retry para requisições de negócio, pois retries indiscriminados podem duplicar operações. Antes de produção, executar ensaios controlados de falha em ambiente isolado, definir SLOs, timeouts globais, política de retry idempotente e procedimento operacional de recuperação.

Nenhuma integração financeira externa está habilitada neste marco.
