# Operação segura de provedores externos

> Estado: **bloqueado para produção e para integração financeira real**. Este documento define controles que o ambiente de implantação deverá aplicar; não afirma que firewall ou gestor de segredos já esteja provisionado.

## Controles aplicados no código

- HTTPS obrigatório, porta 443, allowlist exata e DNS exclusivamente global.
- Resolução DNS com prazo absoluto de 2 segundos e limite global de quatro consultas bloqueadas simultâneas por processo. Uma consulta que excede o prazo fica em thread daemon; seu slot só é liberado quando a chamada de sistema termina, evitando crescimento ilimitado de threads.
- Conexão TCP e handshake TLS compartilham um orçamento absoluto de 3 segundos entre todos os endereços DNS.
- O socket conecta ao IP validado e mantém o hostname original para SNI e validação de certificado.
- Respostas e cabeçalhos têm limites estritos; redirects, compressão, chunked, JSON ambíguo e UTF-8 inválido são recusados.
- Cabeçalhos de credenciais Authorization, Proxy-Authorization, Cookie e Set-Cookie são recusados. Ainda não existe integração com gestor de segredos.
- O transporte continua desconectado da ingestão. A única ingestão disponível é MOCK.

## Controles obrigatórios antes de qualquer integração

### Egress de rede

1. Executar o backend em rede privada, sem exposição direta à internet.
2. Aplicar política de saída no firewall, security group ou egress gateway: negar por padrão; permitir DNS somente para resolvedores aprovados; permitir TCP 443 somente para destinos do provedor aprovado.
3. Bloquear explicitamente loopback, RFC1918, link-local, multicast, IPv4/IPv6 de metadados e redes internas também na camada de rede. A checagem no processo não substitui firewall.
4. Preferir egress gateway com política FQDN e validação de IP no momento da conexão para provedores com IPs rotativos. Não criar exceção ampla de saída para qualquer destino 443.
5. Não habilitar proxies ambientais sem uma política equivalente que preserve validação de destino, TLS e logs.

### Segredos

1. Usar secret manager do ambiente, com identidade de workload e menor privilégio.
2. Não colocar tokens em URL, código, .env.example, logs, exceções ou artefatos CI.
3. Redigir cabeçalhos e valores sensíveis em logs/traces; rotacionar credenciais e preferir tokens de curta duração.
4. Não remover o bloqueio atual de cabeçalhos de credenciais até existir um adaptador que obtenha segredos diretamente do secret manager.

### Limites, resiliência e observabilidade

1. Rate limit e circuit breaker devem ser compartilhados entre réplicas (Redis ou gateway), por provedor e credencial; controles apenas em memória não são suficientes em implantação horizontal.
2. Definir limites de concorrência, taxa, timeout total, orçamento diário e política de backoff com jitter. Não repetir automaticamente POSTs ou ingestões não idempotentes.
3. Cache deve carregar fonte, timestamp, moeda, unidade, frequência e status de qualidade; não servir dado antigo como atual.
4. Emitir métricas de latência DNS/TCP/TLS/HTTP, falhas por classe, respostas rejeitadas, circuit breaker e idade dos dados. Nunca registrar payloads/segredos indiscriminadamente.
5. Configurar alertas e retenção de logs sem dados pessoais ou credenciais desnecessárias.

### API e operação

- Implementar autenticação e autorização por recurso/tenant antes de expor endpoints.
- Aplicar rate limit e quotas também nos endpoints públicos da API.
- Executar SAST, análise de dependências Python (pip-audit), testes de carga e revisão externa antes da produção.
- Confirmar regras de egress, secret manager, alertas, backups e procedimento de rotação no ambiente real.

## Critérios de liberação

A integração externa só poderá ser proposta depois de: (a) CI integral verde; (b) testes HTTPS controlados e negativos; (c) egress policy aplicada e verificada no ambiente; (d) secret manager integrado; (e) rate limit/circuit breaker compartilhados; (f) autenticação/autorização; (g) observabilidade e alertas; (h) revisão de segurança e compatibilidade contratual do provedor.

Até que todos os critérios sejam evidenciados, mantenha somente o provedor MOCK.