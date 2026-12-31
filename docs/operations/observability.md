# Observabilidade operacional

## Sinais emitidos

- Logs de acesso em JSON pelo logger `investai.access`.
- Identificador de correlação gerado pelo servidor e devolvido em `X-Request-ID`.
- Contador Prometheus `investai_http_requests_total`, segmentado por método, rota declarada e status HTTP.
- Histograma `investai_http_request_duration_seconds`, segmentado por método e rota declarada.
- `GET /metrics` publica o formato Prometheus e fica fora do OpenAPI público.

## Privacidade e cardinalidade

Os logs registram somente evento, request ID, método, template da rota, status e duração. Não registram URL completa, query string, cabeçalhos, cookies, corpo, tokens, credenciais ou mensagens de exceção. Rotas não reconhecidas usam o rótulo fixo `unmatched`, evitando cardinalidade baseada em caminhos arbitrários.

O request ID é criado pelo servidor em cada requisição; valores enviados pelo cliente não são aceitos como identidade de correlação. Não adicionar labels com IDs de usuário, ativos, tokens, IPs ou valores livres.

## Operação

- O endpoint `/metrics` exige autenticação da aplicação e a função `ADMIN`; requisições sem uma sessão/token ADMIN válido são rejeitadas. A rota está fora do OpenAPI público, mas isso não substitui o controle de acesso.
- O coletor deve acessar `/metrics` por rede interna e usar um mecanismo de credenciais compatível com a autenticação ADMIN. Não grave tokens pessoais de longa duração em arquivos versionados, imagens ou configuração aberta; prefira um proxy/adaptador interno com identidade de serviço e rotação de credenciais.
- Não exponha `/metrics` diretamente à internet. Restrinja também o acesso de rede e monitore tentativas de acesso não autorizado.
- Configure o coletor para enviar os logs do processo para armazenamento central com retenção e acesso restritos.
- Alertas iniciais sugeridos: aumento sustentado de respostas 5xx, p95 de latência, indisponibilidade de Redis/PostgreSQL e ausência de scrape.
- O contêiner `postgres-backup` expõe estado `healthy/unhealthy` verificando a idade do backup mais recente e seu checksum SHA-256. O limite padrão é 1500 minutos (`BACKUP_MAX_AGE_MINUTES`), ligeiramente superior ao intervalo diário padrão.
- O healthcheck detecta ausência, atraso ou corrupção do último backup, mas o estado do Docker não envia alertas por si só. O orquestrador/monitor externo precisa coletar e encaminhar a transição para `unhealthy`.
- O perfil Compose opcional `monitoring` adiciona Prometheus, Blackbox Exporter e Alertmanager. Prometheus verifica `/health` e `/ready` pela rede interna; não faz scrape de `/metrics` e não exige credenciais ADMIN.
- As regras `InvestAIEndpointUnavailable` e `InvestAIEndpointSlow` disparam após 2 minutos de falha e 5 minutos acima de 2 segundos, respectivamente. O Alertmanager agrupa eventos, repete notificações a cada 4 horas e encaminha resoluções.
- O relay de alertas aceita apenas POST JSON no caminho interno `/alerts` e encaminha o conteúdo para um destino HTTPS definido por `ALERT_WEBHOOK_URL`. Redirecionamentos HTTP são recusados; payloads acima de 1 MiB são rejeitados; conteúdo e cabeçalhos não são registrados.
- Para iniciar o stack local, forneça a URL de webhook por variável de ambiente injetada pelo ambiente de execução/gerenciador de segredos (nunca por arquivo versionado):
  ```bash
  ALERT_WEBHOOK_URL='https://seu-destino-webhook' docker compose --profile application --profile backup --profile monitoring up -d
  ```
  Não compartilhe a URL, pois ela pode conter credenciais. A variável de ambiente pode ser inspecionada por administradores do host; em staging, prefira injeção protegida pelo orquestrador.
- Prometheus e Alertmanager publicam suas interfaces somente em `127.0.0.1:9090` e `127.0.0.1:9093`; não as exponha publicamente. O relay não publica porta no host e participa de uma rede privada separada, compartilhada somente com o Alertmanager; a API não tem acesso direto ao relay.
- O perfil `monitoring` também coleta métricas diretas de PostgreSQL e Redis por exporters dedicados, sem publicar suas portas no host. O PostgreSQL exporter conecta pela rede privada de dados; o Redis exporter também permanece restrito às redes internas.
- Em staging/produção, configure `POSTGRES_EXPORTER_USER` e `POSTGRES_EXPORTER_PASSWORD` para uma conta exclusiva de monitoramento com privilégio mínimo (por exemplo, `pg_monitor`), em vez de reutilizar a conta da aplicação. Exemplo de provisionamento pelo administrador do banco: `CREATE ROLE investai_monitor LOGIN PASSWORD '<senha-forte>'; GRANT pg_monitor TO investai_monitor;`. Injete a senha pelo gerenciador de segredos; não a versione.
- Alertas `InvestAIPostgreSQLUnavailable` e `InvestAIRedisUnavailable` detectam falhas reportadas pelos exporters; `InvestAIMonitoringExporterDown` detecta falha de coleta. Esses sinais complementam, mas não substituem, a readiness da API.
- O serviço de backup publica métricas Prometheus em um volume dedicado, separado dos arquivos de backup. O Node Exporter monta esse volume em modo somente leitura e expõe apenas as métricas do coletor textfile; o volume dos dumps não é compartilhado com o exporter, o socket Docker não é montado e nenhum privilégio de controle do host é concedido.
- As métricas registram o timestamp do último backup bem-sucedido, o timestamp da última tentativa e o resultado dessa tentativa. Uma falha não apaga o timestamp do último sucesso; o arquivo é substituído atomicamente para que o coletor nunca leia um conteúdo parcial.
- Os alertas `InvestAIBackupMissingOrStale`, `InvestAIBackupAttemptFailed` e `InvestAIBackupMetricsExporterDown` detectam ausência/atraso, falha na última tentativa e indisponibilidade do coletor. O limite de atraso do alerta é 25 horas (90.000 segundos), alinhado à janela operacional padrão de 1.500 minutos.
- O healthcheck existente continua verificando diretamente a idade e o SHA-256 do backup. As métricas complementam esse healthcheck; elas não substituem um teste periódico de restauração.
- Para gerar as métricas de backup, ative os perfis `backup` e `monitoring` junto ao perfil `application`, quando a aplicação também for necessária. O coletor pode iniciar antes do primeiro backup; nesse caso, o alerta de backup ausente permanece ativo até a primeira execução bem-sucedida.
- Não há infraestrutura real de staging nem destino real de webhook provisionados neste marco; a entrega fim a fim de alertas precisa ser verificada no ambiente que fornecer `ALERT_WEBHOOK_URL`.

## Limites deste marco

As métricas são por processo e em memória; em múltiplas réplicas, o Prometheus deve fazer scrape de cada instância e agregar os resultados. Não há persistência local de métricas. O middleware não substitui tracing distribuído, auditoria de ações de negócio, monitoramento de infraestrutura, proteção de rede ou autenticação/autorização.

## Verificação

A CI testa geração de request ID, logs sem query/credenciais, labels de rota de baixa cardinalidade, endpoint Prometheus e ciclo de vida do cliente Redis. Também valida o Compose do perfil de monitoramento, compila o relay e verifica as configurações Prometheus e Alertmanager com suas ferramentas oficiais.
