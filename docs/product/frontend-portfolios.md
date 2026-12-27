# Interface web de carteiras e watchlists

## Configuração local

A interface Vite usa `VITE_API_BASE_URL` como raiz da API, incluindo o prefixo de versão. Para desenvolvimento local, crie `frontend/.env.local` com:

```dotenv
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

O backend aceita por padrão a origem `http://localhost:5173`. Para outro endereço local, configure `CORS_ORIGINS` como uma lista separada por vírgulas. Em produção, a configuração exige origens HTTPS explícitas e rejeita curingas.

## Autenticação no navegador

- Access token permanece apenas em memória JavaScript.
- Refresh token fica em `sessionStorage` e é rotacionado pelo backend.
- Ao abrir/recarregar a aba, a interface tenta renovar a sessão.
- Ao sair, chama o endpoint de logout e limpa o refresh token local.
- Não são usados cookies cross-site nem `localStorage`.

O armazenamento em `sessionStorage` reduz persistência entre sessões, mas não elimina riscos de XSS. Antes de produção, configurar CSP, política de segurança de conteúdo, HTTPS e revisão de segurança do frontend.

## Funcionalidades

- Login e cadastro.
- Visão geral das carteiras, operações e watchlist.
- Criar e desativar carteiras (histórico preservado).
- Registrar operações simuladas BUY/SELL com chave de idempotência gerada no navegador.
- Visualizar posições, fluxo líquido e histórico.
- Adicionar/remover ativos da watchlist.

O catálogo atualmente lista até 100 ativos por requisição. A tela não cria ativos: o catálogo global é administrado por usuários ADMIN.

## Semântica dos números

O painel apresenta o fluxo líquido registrado (compras menos vendas) usando os preços digitados nas operações. Isso não é rentabilidade, valorização a mercado, patrimônio atual, retorno ajustado a risco nem cálculo fiscal. Não há cotação ao vivo nem integração com corretoras.
