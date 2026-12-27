# InvestAI — vitrine pública

Esta pasta contém apenas a página institucional estática publicada pelo GitHub Pages.

## Separação de responsabilidades

- O site é independente do frontend operacional em `frontend/`.
- Não importa módulos da aplicação React nem acessa a API.
- Não contém formulários de autenticação, credenciais, dados pessoais ou operações financeiras.
- Não realiza chamadas de rede em tempo de execução; o gráfico é explicitamente ilustrativo.
- O backend, banco de dados, Redis e os fluxos existentes permanecem fora do Pages.

## Publicação

O workflow `.github/workflows/pages.yml` valida esta página em pull requests e publica o conteúdo de `showcase/` após push na branch `main`.

URL esperada: https://luisdev171.github.io/InvestAI/

A publicação só fica ativa após o GitHub Pages estar habilitado para usar GitHub Actions nas configurações do repositório.
