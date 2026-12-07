# Tasks

## 1. Contrato e artefato
- [x] 1.1 Implementar seleção de fonte e manifesto web-only com verificação ARM64, hash e tag isolada; validar recusas de fonte/backend/configuração e arquivo divergente por testes de contrato. Evidência: `python -m unittest scripts.test_web_only_release_contract -v`, seis testes sintéticos aprovados em 07/12/2026.

## 2. Publicação e recuperação
- [x] 2.1 Implementar adaptador exclusivo web com inventário sem escrita, aprovação protegida, lock e primitives existentes de modelagem/troca/journal; validar mudança de peers, aprovação inválida, saúde, IDs e recuperação sintética. Evidências em `validation.md`.
- [x] 2.2 Integrar workflow manual de build/inventário/publicação/recuperação e bootstrap fixado no SHA; validar YAML/Bash, permissões, limites de origem e ausência de mutação no inventário. Inclui stage protegido; evidências em `validation.md`.

## 3. Integração e janela
- [ ] 3.1 Executar validações operacionais focadas, revisar diff/segredos, publicar PR e obter CI do SHA exato sem repetir suítes produto locais.
- [ ] 3.2 Preparar imagem web ARM64 e inventário atual/fingerprint; publicar na janela autorizada e verificar web/HTTP/peers, mantendo original e evidência recuperável. Gates de CI e environment production permanecem obrigatórios.

## Workflow follow-up
- Sincronização e arquivo somente após revisão humana. Não descartar imagens, contêineres, artifacts ou recibos nesta mudança.
