InvestAI — identidade e controle de acesso

CONTRATOS DE AUTENTICACAO
POST /api/v1/auth/register cria conta com papel USER; o cliente nao escolhe papel.
POST /api/v1/auth/login valida credenciais e cria sessao.
POST /api/v1/auth/refresh troca refresh token de uso unico por outro.
POST /api/v1/auth/logout revoga a sessao atual.
GET /api/v1/auth/me retorna perfil do usuario autenticado.

Access token: JWT HS256, issuer/audience verificados, validade de 15 minutos. Refresh token: aleatorio e opaco, armazenado somente como SHA-256; a rotacao usa UPDATE condicional no banco para impedir que duas renovacoes concorrentes consumam o mesmo token com sucesso. Sessao revogada invalida access tokens associados porque a API valida a sessao no banco em cada requisicao autenticada.

Senhas usam Argon2id com custo explicito. Login retorna mensagem generica para conta inexistente, senha incorreta ou conta inativa. Cadastro sempre cria USER; somente USER e ADMIN sao aceitos.

ROTAS E PERMISSOES
Leituras de ativos, fontes e cotacoes permanecem publicas por serem dados de referencia compartilhados. Escrita de ativos, fontes, cotacoes e ingestao MOCK exige ADMIN. Cadastro publico nunca concede privilegios administrativos.

CONFIGURACAO E MIGRACAO
Defina AUTH_SECRET_KEY com segredo aleatorio exclusivo de pelo menos 32 bytes por ambiente. Nao reutilize o valor de exemplo. APP_ENV=production rejeita a chave de desenvolvimento. A migration 0003 adiciona password_hash nullable para preservar contas antigas; contas legadas nao autenticam ate fluxo explicito de definicao/reset de senha. Nenhuma senha ficticia foi atribuida.

BOOTSTRAP ADMINISTRATIVO
O cadastro publico nao cria administradores. Promova a primeira conta por processo controlado e auditado de provisionamento no banco, alterando somente users.role apos confirmar a identidade do operador. Nao exponha isso como endpoint publico nem armazene credenciais no repositorio.

LIMITACOES ANTES DE PRODUCAO
- Monitorar e ajustar os limites Redis por ambiente; adicionar detecção adaptativa de credential stuffing. Limites: cadastro 5/h por identidade e 30/h por IP; login 10/min por identidade e 60/min por IP; refresh 30/min por token e 120/min por IP.
- Confirmacao de e-mail, recuperacao/alteracao de senha e MFA para administradores.
- Expiracao/revogacao em massa e limpeza de sessoes expiradas.
- Recursos privados (carteiras, posicoes, watchlists, relatorios) ainda nao existem nesta base. Ao cria-los, user_id deve ser obrigatorio e toda consulta deve ser escopada pelo usuario autenticado.
- Manter /metrics atrás de proxy/rede interna mesmo exigindo papel ADMIN, e configurar o scraper com credencial protegida.
- Revisao externa, gestao de segredos e HTTPS/CORS em implantacao.

A API aplica limites Redis fail-closed nos endpoints de cadastro, login e refresh. Indisponibilidade do Redis bloqueia a autenticação com 503; excesso retorna 429 com Retry-After.\n\nEsta e uma camada inicial de identidade e RBAC, nao certificacao de seguranca nem autorizacao para producao financeira.
