# Preparação de staging: imagens, transporte e recuperação PostgreSQL

Este marco adiciona imagens reproduzíveis para API e frontend, um perfil Compose opcional que serve a SPA e a API pelo mesmo host e um fluxo local de backup/verificação/restauração do PostgreSQL. Ele **não publica** o InvestAI, não provisiona infraestrutura gerenciada e não configura TLS público.

## Modelo de tráfego e confiança no proxy

No perfil `application`, o navegador acessa apenas `http://localhost:8080` no ambiente local:

- Nginx serve a SPA e encaminha `/api/*` para o serviço interno `api:8000`;
- o caminho completo é preservado, por exemplo `/api/v1/auth/refresh`;
- o backend não publica uma porta no host;
- o bundle Vite usa `VITE_API_BASE_URL=/api/v1`, e a CSP usa somente `connect-src 'self'`;
- cookies permanecem host-only, sem atributo `Domain`;
- PostgreSQL e Redis ficam em uma rede de dados separada;
- somente o Nginx recebe endereço estático na rede de proxy, e o Uvicorn confia nesse endereço específico para interpretar `X-Forwarded-For`.

O perfil Compose reserva `172.30.250.0/29` para a rede interna de proxy: Nginx usa `172.30.250.2` e API usa `172.30.250.3`. O backend define `FORWARDED_ALLOW_IPS=172.30.250.2`; não use `*`. O IP do cliente é então obtido do cabeçalho encaminhado somente quando a conexão imediata vem do Nginx confiável.

O HTTP e `REFRESH_COOKIE_SECURE=false` deste perfil são exclusivamente para desenvolvimento local. **Não use este perfil como configuração de produção.** Em produção, TLS deve terminar em um ingress/proxy confiável antes do Nginx, o backend deve receber configuração de produção com `REFRESH_COOKIE_SECURE=true`, e o navegador deve acessar exclusivamente HTTPS.

Em uma implantação com mais de um proxy, `FORWARDED_ALLOW_IPS` precisa listar somente os endereços/CIDRs reais de todos os saltos de proxy confiáveis na cadeia, incluindo o proxy imediatamente anterior ao Uvicorn. Nunca confie em toda a rede ou use `*` quando clientes não confiáveis puderem alcançar a API. O ingress deve sobrescrever/normalizar os cabeçalhos encaminhados recebidos da internet, e o Nginx deve preservar a cadeia de forma controlada. Revise a topologia real antes de definir essa allowlist.

## Executar o stack local integrado

Na raiz do repositório:

```bash
cp .env.example .env
# Troque os valores locais de senha e AUTH_SECRET_KEY antes de iniciar.
docker compose --profile application build
docker compose --profile application run --rm api alembic upgrade head
docker compose --profile application up -d
```

Acesse `http://localhost:8080`. A API não fica publicada diretamente no host; o acesso do navegador passa pelo Nginx. O endpoint de health do frontend é `/healthz`.

O perfil de aplicação é opt-in. O comando anterior `docker compose up -d` continua iniciando somente PostgreSQL e Redis, preservando o fluxo local já documentado.

## Backup automatizado do PostgreSQL (perfil local)

O serviço `postgres-backup` é opt-in e não inicia junto do stack padrão. Para habilitá-lo:

```bash
docker compose --profile backup up -d
```

- O primeiro backup é executado assim que o PostgreSQL fica saudável; os seguintes usam `BACKUP_INTERVAL_SECONDS` (padrão: 86400 segundos).
- `BACKUP_RETENTION_DAYS` controla a retenção local (padrão: 14 dias).
- Os arquivos usam formato custom do `pg_dump`, permissões restritas e checksum SHA-256.
- Os backups ficam no volume Docker `investai_postgres_backups`; o volume não é cópia externa nem proteção contra perda do host.
- Falhas de backup são registradas sem imprimir credenciais e o serviço tenta novamente no próximo intervalo.

Para inspecionar o volume local:

```bash
docker run --rm -v investai_postgres_backups:/backups:ro postgres:16-alpine ls -lh /backups
```

Para staging real, exporte os arquivos para armazenamento externo com criptografia em trânsito e repouso, controle de acesso separado, retenção definida e monitoramento de falha/idade do último backup. Não considere o volume local como estratégia de disaster recovery. Configure as credenciais por secret manager do ambiente; não as grave no Compose, nos scripts, nos logs ou em artefatos.

## Restauração controlada

A restauração usa um banco de destino explícito, valida o checksum e a estrutura do arquivo antes de executar `pg_restore`. A opção `--clean --if-exists` substitui objetos existentes no banco de destino; portanto, use um banco isolado e confirme o destino antes de executar.

Exemplo para restaurar em um banco previamente criado chamado `investai_restore_check`:

```bash
docker compose exec postgres createdb -U "$POSTGRES_USER" investai_restore_check
docker run --rm \
  --network investai_data \
  -e PGHOST=postgres -e PGUSER="$POSTGRES_USER" \
  -e PGPASSWORD="$POSTGRES_PASSWORD" \
  -e RESTORE_CONFIRM=YES \
  -e RESTORE_TARGET_DATABASE=investai_restore_check \
  -e BACKUP_FILE=/backups/ARQUIVO.dump \
  -v investai_postgres_backups:/backups:ro \
  -v "$PWD/scripts:/opt/investai/scripts:ro" \
  postgres:16-alpine sh /opt/investai/scripts/restore_postgres.sh
```

O nome real da rede Docker pode variar por projeto Compose; confirme-o com `docker network ls`. Depois da restauração, valide a revisão Alembic, contagens/integridade esperadas e jornadas funcionais antes de liberar tráfego. Nunca restaure sobre o banco ativo como primeiro teste.


## Backup automatizado do PostgreSQL (perfil local)

O serviço `postgres-backup` é opt-in e não inicia junto do stack padrão. Para habilitá-lo:

```bash
docker compose --profile backup up -d
```

- O primeiro backup é executado assim que o PostgreSQL fica saudável; os seguintes usam `BACKUP_INTERVAL_SECONDS` (padrão: 86400 segundos).
- `BACKUP_RETENTION_DAYS` controla a retenção local (padrão: 14 dias).
- Os arquivos usam formato custom do `pg_dump`, permissões restritas e checksum SHA-256.
- Os backups ficam no volume Docker `investai_postgres_backups`; esse volume não é cópia externa nem proteção contra perda do host.
- Falhas são registradas sem imprimir credenciais e o serviço tenta novamente no próximo intervalo.

Para staging real, exporte os arquivos para armazenamento externo com criptografia em trânsito e repouso, controle de acesso separado, retenção definida e monitoramento de falha/idade do último backup. Não considere o volume local como estratégia de disaster recovery.

## Restauração controlada

A restauração exige um banco de destino explícito, valida o checksum e a estrutura do arquivo antes de executar `pg_restore`. A opção `--clean --if-exists` substitui objetos existentes no banco de destino; use um banco isolado e confirme o destino antes de executar.

```bash
# Exemplo: defina as variáveis PGHOST, PGUSER e PGPASSWORD no ambiente.
RESTORE_CONFIRM=YES \
RESTORE_TARGET_DATABASE=investai_restore_check \
BACKUP_FILE=/backups/ARQUIVO.dump \
sh scripts/restore_postgres.sh
```

Crie o banco de destino previamente. Depois da restauração, valide a revisão Alembic, contagens/integridade esperadas e jornadas funcionais antes de liberar tráfego. Nunca restaure sobre o banco ativo como primeiro teste.

## Construir imagens separadamente

```bash
docker build -t investai-api:staging ./backend
docker build --build-arg VITE_API_BASE_URL=/api/v1 -t investai-web:staging ./frontend
```

Para um frontend realmente cross-origin legado, o Dockerfile ainda aceita uma URL HTTPS explícita de API. Esse modo não atende ao contrato atual de cookie host-only + CSRF e não deve ser usado para este fluxo de autenticação.

## Migrações e segredos

A imagem da API não executa migrações automaticamente. Execute uma tarefa única antes de iniciar uma nova versão:

```bash
docker compose --profile application run --rm api alembic upgrade head
```

O arquivo `.env` deve ficar fora do controle de versão. Não use os valores de exemplo em ambientes compartilhados. Não inclua segredos em argumentos de build, imagens, logs, commits ou artefatos de CI.

## Dependências e rede

- PostgreSQL e Redis são serviços separados, privados e persistentes.
- Não exponha Redis, PostgreSQL, `/metrics` ou documentação OpenAPI publicamente.
- Restrinja o egress da API aos serviços necessários; provedores financeiros permanecem desabilitados.
- Crie o primeiro ADMIN por procedimento controlado; o cadastro público cria apenas usuários USER.

## Verificações antes de homologação

1. Construir as duas imagens e verificar que os processos não executam como root.
2. Verificar o proxy Nginx com caminho `/api/v1` e ausência de exposição da porta da API.
3. Confirmar que apenas o endereço do Nginx é confiável para cabeçalhos encaminhados e que clientes não confiáveis não podem falsificar IP.
4. Aplicar migrações em banco isolado e verificar `/health` e `/ready`.
5. Testar cadastro, login, renovação, logout e isolamento entre usuários no mesmo host.
6. Verificar cookies HttpOnly/Secure no ambiente HTTPS controlado, CSRF e Origin.
7. Verificar CSP `connect-src 'self'`, cabeçalhos, logs sem segredos e acesso restrito a métricas.
8. Gerar backup, validar checksum, restaurar em banco isolado e verificar os dados restaurados.
9. Simular indisponibilidade de Redis/PostgreSQL e validar recuperação.
10. Documentar rollback da aplicação e restauração do banco.

## Limitações conhecidas

A CI constrói as imagens e verifica o encaminhamento HTTP do Nginx para um upstream controlado, além de conferir o bundle SPA e a execução sem root. Os testes de proxy verificam a confiança em cabeçalhos encaminhados. O novo teste de backup usa um PostgreSQL descartável, valida checksum e restaura em outro banco descartável; ele não valida storage remoto, criptografia gerenciada, RPO/RTO ou recuperação de um ambiente real. Ainda é necessário provisionar serviços isolados, secrets, DNS/TLS, políticas de rede, alertas e executar jornadas de navegador por HTTPS no ambiente escolhido. Nenhuma implantação pública é feita por este marco.
