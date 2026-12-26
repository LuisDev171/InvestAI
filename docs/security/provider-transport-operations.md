# Operação segura de provedores externos

> Estado: **bloqueado para produção e para integração financeira real**. Os controles Redis foram adicionados ao código e aguardam validação integral na CI. Firewall e gestor de segredos dependem do ambiente de implantação.

## Controles no código

- HTTPS obrigatório, porta 443, allowlist exata e DNS exclusivamente global.
- Resolução DNS com prazo absoluto e limite global de consultas bloqueadas simultâneas.
- Conexão TCP e handshake TLS compartilham um orçamento absoluto.
- Conexão ao IP validado, preservando hostname para SNI e validação de certificado.
- Limites estritos para respostas e cabeçalhos; redirects, compressão, chunked, JSON ambíguo e UTF-8 inválido são recusados.
- Cabeçalhos de credenciais permanecem bloqueados até integração com gestor de segredos.
- Rate limiter token-bucket e circuit breaker usam scripts Lua atômicos no Redis, compartilhados entre réplicas.
- Falha do Redis bloqueia a chamada (fail-closed).
- A proteção é uma biblioteca de infraestrutura: não há adaptador externo conectado à ingestão.

## Rate limit e circuit breaker

- Token bucket por identificador de provedor, usando o relógio do Redis e atualização atômica.
- Circuit breaker com estados closed, open e half-open e apenas uma sonda concorrente no estado half-open.
- Resultados tardios de requisições iniciadas antes da abertura não fecham o circuito.
- O chamador futuro deve obter permissão antes de chamar o provedor e registrar sucesso/falha após a resposta.
- Identificadores são transformados em hash para evitar manipulação da estrutura das chaves Redis.

## Controles obrigatórios antes de qualquer integração

### Egress de rede
1. Executar o backend em rede privada, sem exposição direta à internet.
2. Aplicar política de saída no firewall/security group/egress gateway: negar por padrão; DNS apenas para resolvedores aprovados; TCP 443 apenas para destinos aprovados.
3. Bloquear loopback, RFC1918, link-local, multicast, endereços de metadados e redes internas também na camada de rede.
4. Preferir egress gateway com política FQDN e validação do IP no momento da conexão. Não liberar saída ampla para qualquer destino 443.
5. Não habilitar proxies ambientais sem política equivalente de destino e TLS.

### Segredos
1. Usar secret manager com identidade de workload e menor privilégio.
2. Não colocar tokens em URL, código, .env.example, logs, exceções ou artefatos CI.
3. Redigir valores sensíveis em logs/traces e rotacionar credenciais.
4. Não remover o bloqueio atual de cabeçalhos de credenciais até obter segredos diretamente do secret manager.

### Observabilidade e operação
1. Medir latência DNS/TCP/TLS/HTTP, falhas, rejeições, estado do circuito, rate-limit e idade dos dados.
2. Definir orçamento diário, concorrência e backoff com jitter no adaptador futuro; não repetir operações não idempotentes automaticamente.
3. Cache deve preservar fonte, timestamp, moeda, unidade, frequência e qualidade.
4. Configurar alertas e logs sem dados pessoais ou credenciais desnecessárias.
5. Implementar autenticação/autorização por recurso/tenant e quotas nos endpoints públicos.

## Critérios de liberação

A integração externa só poderá ser proposta depois de: CI integral verde; testes HTTPS controlados; egress aplicado e verificado; secret manager integrado; rate limit/circuit breaker compartilhados; autenticação/autorização; observabilidade/alertas; revisão de segurança e compatibilidade contratual do provedor.

Até que todos os critérios sejam evidenciados, mantenha somente o provedor MOCK.
