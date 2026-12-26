# Visão arquitetural — InvestAI

## Objetivo
Plataforma de análise, comparação e simulação financeira com rastreabilidade de dados, cálculos determinísticos e separação explícita entre dados históricos e cenários hipotéticos.

## Estilo arquitetural
A primeira versão utiliza um monólito modular. Os módulos compartilham o mesmo processo, mas mantêm limites de domínio claros. Microsserviços só serão considerados quando houver necessidade operacional comprovada.

## Contextos de domínio
- Identidade: usuários, autenticação, sessões e permissões.
- Catálogo: classes, produtos e características dos ativos.
- Dados de mercado: conectores, normalização, proveniência e atualização.
- Análise: métricas, critérios e explicabilidade.
- Simulação: premissas, fórmulas, cenários e memória de cálculo.
- Carteiras: posições declaradas pelo usuário e carteiras hipotéticas.
- Relatórios: documentos e trilha das fontes utilizadas.
- Assistente: explicações com dados validados.
- Auditoria: eventos e rastreabilidade administrativa.

## Camadas
1. API: valida HTTP, autentica e traduz requisições.
2. Aplicação: coordena casos de uso.
3. Domínio: regras de negócio e cálculos puros.
4. Infraestrutura: banco, cache, provedores externos e filas.

Rotas não devem conter cálculos financeiros complexos nem consultas SQL ad hoc.

## Dados financeiros
Cada observação deverá carregar, quando aplicável, fonte, instante de coleta, data de referência, unidade, periodicidade, metodologia e status de qualidade. Valores ausentes não serão substituídos silenciosamente por zero. Dados simulados serão identificados como simulados.

## Segurança
- Autorização no servidor para todo recurso privado.
- Senhas com algoritmo de hash apropriado.
- Segredos somente em ambiente seguro.
- Logs sem credenciais ou tokens.
- Testes de isolamento entre usuários.
- Migrações versionadas e backups testáveis.

## Decisões
- Monólito modular antes de microsserviços.
- PostgreSQL como fonte persistente principal.
- Redis para cache/filas, nunca como fonte oficial.
- Cálculos determinísticos fora do modelo de IA.
- Dados com fonte e data antes de rankings ou explicações.
- Sem aconselhamento individualizado no escopo inicial.

## Evolução planejada
1. Fundação e health check.
2. Persistência e migrações.
3. Autenticação e autorização.
4. Catálogo e proveniência de dados.
5. Motor de simulação com testes de referência.
6. Métricas de risco e comparador.
7. Carteiras e relatórios.
8. Assistente fundamentado em dados.
9. Observabilidade, segurança e deploy.
