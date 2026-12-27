# Preparação de staging: imagens de contêiner

Este marco adiciona imagens reproduzíveis para API e frontend. Ele **não publica** o InvestAI e não cria serviços gerenciados de PostgreSQL ou Redis.

## Construir localmente

Na raiz do repositório:

```bash
docker build -t investai-api:staging ./backend
docker build --build-arg VITE_API_BASE_URL=https://api.staging.example.com/api/v1 -t investai-web:staging ./frontend
```

Substitua o domínio de exemplo pelo endereço HTTPS real da API de homologação antes de construir o frontend. O endereço é incorporado ao bundle Vite durante o build; alterar uma variável do contêiner depois não modifica o bundle estático.

## Executar a API

A imagem da API escuta na porta 8000 e executa como usuário sem privilégios. Ela não executa migrações automaticamente.

Antes de iniciar uma nova versão, execute uma tarefa única de migração usando a mesma imagem e as mesmas variáveis de ambiente do serviço:

```bash
docker run --rm --env-file /caminho/seguro/investai-staging.env investai-api:staging alembic upgrade head
```

Depois, inicie o serviço API com as mesmas configurações. O arquivo de ambiente deve ficar fora do repositório e conter, no mínimo, `APP_ENV=production`, `APP_DEBUG=false`, `DATABASE_URL`, `REDIS_URL`, `AUTH_SECRET_KEY` forte e único, e `CORS_ORIGINS` com a origem HTTPS exata do frontend.

Não use os valores de exemplo de `.env.example`. Não inclua segredos em argumentos de build, imagens, logs, commits ou artefatos de CI.

## Executar o frontend

Publique a imagem web atrás de HTTPS e configure `VITE_API_BASE_URL` no build para a URL HTTPS da API, incluindo `/api/v1`. O Nginx atende na porta 8080, serve rotas SPA e fornece verificações básicas de segurança e health check.

A imagem web usa a distribuição Nginx unprivileged e executa sem root. O build exige `VITE_API_BASE_URL` explícita para impedir que uma imagem de homologação seja criada apontando silenciosamente para localhost. A configuração repete os cabeçalhos de segurança nas localizações com políticas de cache, preservando-os após a substituição de cabeçalhos do Nginx. Ainda assim, não define CSP. A política CSP deve ser elaborada e testada separadamente para evitar quebrar os recursos legítimos do frontend. TLS deve terminar em um proxy/ingress gerenciado e confiável.

## Dependências e rede

- PostgreSQL e Redis devem ser serviços separados, privados e persistentes, não embutidos nas imagens.
- Não exponha Redis, PostgreSQL, `/metrics` ou documentação OpenAPI publicamente.
- Permita que a API alcance apenas os serviços necessários. A integração de provedores financeiros permanece desabilitada.
- Configure backup, retenção, restauração testada, alertas e limites de recursos antes de aceitar dados de teste.
- Crie o primeiro ADMIN por procedimento controlado; o cadastro público cria apenas usuários USER.

## Verificações antes de homologação

1. Construir as duas imagens e verificar que os processos não executam como root.
2. Aplicar migrações em banco isolado e verificar `/health` e `/ready`.
3. Testar cadastro, login, renovação, logout e isolamento entre usuários.
4. Testar criação/desativação de carteira, operações simuladas, repetição idempotente e watchlist.
5. Verificar CORS, HTTPS, cabeçalhos, logs sem segredos e acesso restrito a métricas.
6. Simular indisponibilidade de Redis/PostgreSQL e validar recuperação.
7. Documentar rollback da aplicação e restauração do banco.

## Limitações conhecidas

A CI constrói as imagens, inicia os dois contêineres, verifica endpoints HTTP, confere o bundle SPA e valida que ambos os processos executam com UID diferente de zero. Isso não equivale a executar um ambiente completo. Ainda é necessário escolher o provedor, provisionar PostgreSQL/Redis isolados, configurar secrets, DNS/TLS, políticas de rede e executar testes de navegador em staging. Nenhuma implantação pública é feita por este marco.
