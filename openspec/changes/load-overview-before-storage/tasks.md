# Tasks

## 1. Contrato e diagnóstico
- [x] 1.1 Confirmar no código publicado e em medição READ ONLY a diferença entre COUNT de fotos e coleta física; registrar proposta/design antes do código.

## 2. Implementação
- [x] 2.1 Implementar e validar a projeção rápida compatível e o endpoint de storage autorizado por tenant, sem duplicar medição/cache. Quatro contratos backend e Ruff aprovados; evidências em validation.md.
- [x] 2.2 Carregar resumo, storage e carteira independentemente; validar pendência e falha de storage sem bloquear o painel. Regressões falharam antes e passaram depois; 14 testes da Visão Geral aprovados.

## 3. Integração
- [x] 3.1 Executar testes dirigidos, lint, typecheck/build, OpenSpec, revisão de diff/segredos e registrar limites; preservar UI/Aparência, hotfixes e fechamento B1. Evidências e limites em validation.md; Gitleaks permanece gate próprio da CI.
- [x] 3.2 Incluir os commits relacionados na candidata e obter CI do SHA exato. PR draft #508, SHA `6fbdc4a7b265c275833c96500641538e15fb8ba8`, CI #1687/run 47453615925 success conferido após retorno do proprietário. Publicação/validação autenticada continuam sujeitas aos gates operacionais da composição.
