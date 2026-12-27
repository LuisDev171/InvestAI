# Preparação de staging: imagens e transporte same-origin

Este marco adiciona imagens reproduzíveis para API e frontend e um perfil Compose opcional que serve a SPA e a API pelo mesmo host. Ele **não publica** o InvestAI, não provisiona infraestrutura gerenciada e não configura TLS público.

## Modelo de tráfego

No perfil `application`, o navegador acessa apenas `http://localhost:8080` no ambiente local:

- Nginx serve a SPA e encaminha `/api/*` para o serviço interno `api:8000`;
- o caminho completo é preservado, por exemplo `/api/v1/auth/refresh`;
- o backend não publica uma porta no host;
- o bundle Vite usa `VITE_API_BASE_URL=/api/v1`, e a CSP usa somente `connect-src 'self'`;
- cookies permanecem host-only, sem atributo `Domain`.

O HTTP e `REFRESH_COOKIE_SECURE=false` deste perfil são exclusivamente para desenvolvimento local. **Não use este perfil como configuração de produção.** Em produção, TLS deve terminar em um ingress/proxy confiável antes do Nginx, o backend deve receber configuração de produção com `REFRESH_COOKIE_SECURE=true`, e o navegador deve acessar exclusivamente HTTPS. A terminação TLS e os cabeçalhos de proxy confiáveis ainda precisam ser configurados e testados no ambiente escolhido.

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
- Configure backups, retenção, restauração testada, alertas e limites de recursos antes de aceitar dados de teste.
- Crie o primeiro ADMIN por procedimento controlado; o cadastro público cria apenas usuários USER.

## Verificações antes de homologação

1. Construir as duas imagens e verificar que os processos não executam como root.
2. Verificar o proxy Nginx com caminho `/api/v1` e ausência de exposição da porta da API.
3. Aplicar migrações em banco isolado e verificar `/health` e `/ready`.
4. Testar cadastro, login, renovação, logout e isolamento entre usuários no mesmo host.
5. Verificar cookies HttpOnly/Secure no ambiente HTTPS controlado, CSRF e Origin.
6. Verificar CSP `connect-src 'self'`, cabeçalhos, logs sem segredos e acesso restrito a métricas.
7. Simular indisponibilidade de Redis/PostgreSQL e validar recuperação.
8. Documentar rollback da aplicação e restauração do banco.

## Limitações conhecidas

A CI constrói as imagens e verifica o encaminhamento HTTP do Nginx para um upstream controlado, além de conferir o bundle SPA e a execução sem root. Isso não equivale a um staging completo. Ainda é necessário provisionar serviços isolados, secrets, DNS/TLS, políticas de rede e executar jornadas de navegador por HTTPS no ambiente escolhido. Nenhuma implantação pública é feita por este marco.
