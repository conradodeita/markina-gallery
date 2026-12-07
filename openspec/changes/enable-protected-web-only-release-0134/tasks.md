# Tasks

## 1. Contrato e artefato
- [x] 1.1 Implementar seleção de fonte e manifesto web-only com verificação ARM64, hash e tag isolada; validar recusas de fonte/backend/configuração e arquivo divergente por testes de contrato. Evidência: `python -m unittest scripts.test_web_only_release_contract -v`, seis testes sintéticos aprovados em 07/12/2026.

## 2. Publicação e recuperação
- [x] 2.1 Implementar adaptador exclusivo web com inventário sem escrita, aprovação protegida, lock e primitives existentes de modelagem/troca/journal; validar mudança de peers, aprovação inválida, saúde, IDs e recuperação sintética. Evidências em `validation.md`.
- [x] 2.2 Integrar workflow manual de build/inventário/publicação/recuperação e bootstrap fixado no SHA; validar YAML/Bash, permissões, limites de origem e ausência de mutação no inventário. Inclui stage protegido; evidências em `validation.md`.

- [x] 2.3 Corrigir gate de projeto do inventário para preservar identidade gerada pela ponte, reproduzir a recusa com fixture sintética, validar projetos terceiros e as outras fronteiras antes de novo push. Diagnóstico: run `47801897299`, sem troca de serviço. Teste antes: um caso passa/um falha; depois: 35 testes focados e 30 subtests aprovados; Ruff aprovado. Evidência em `validation.md`.

## 3. Integração e janela
- [x] 3.1 Executar validações operacionais focadas, revisar diff/segredos, publicar PR e obter CI do SHA exato sem repetir suítes produto locais. PR #518: CI `47791432774` aprovada para `38b1f3044befaae579117635280f30c94fe9d9fc`; integrado em `4cef2186cbe361de0266ad67171b87c96c390f3c` em 07/12/2026. CI push/main ainda é gate da publicação (3.2).
- [ ] 3.2 Preparar imagem web ARM64 e inventário atual/fingerprint; publicar na janela autorizada e verificar web/HTTP/peers, mantendo original e evidência recuperável. Gates de CI e environment production permanecem obrigatórios.

## Workflow follow-up
- Sincronização e arquivo somente após revisão humana. Não descartar imagens, contêineres, artifacts ou recibos nesta mudança.
