# Tasks

## 1. Modal de aceite no fluxo de upload

- [x] 1.1 Especificar preflight, diálogo acessível, aceite afirmativo, fallback 409 fail-closed, retomada manual e preservação da elegibilidade de compra sem aceite. Evidência: openspec validate show-terms-before-photographer-upload --strict válido e git diff --check limpo antes de qualquer código.
- [x] 1.2 Integrar preflight no submit antes de hashing, duplicidade, cadastro, lote ou transferência; abrir o diálogo com status confirmado, tratar falhas em modo fechado e interromper o loop no primeiro 409 de onboarding no cadastro ou na transferência. Evidência: `gallery-editor.tsx` consulta o status antes de `confirmDuplicateJpegs`/registro; os testes de fluxo provam bloqueio de perfil/API, compatibilidade legada 403, retomada manual e parada no primeiro 409 de cadastro/transferência. Implementação isolada; nenhuma edição na worktree da #458.
- [x] 1.3 Testar status legado 403, status/API indisponível, perfil incompleto, texto/versionamento, checkbox explícito, versão alterada, foco/teclado/mobile, 409 no cadastro e na transferência, parada do loop sem envio subsequente, ausência de reenvio após aceite e preservação da compra sem aceite; executar testes frontend direcionados, lint/typecheck pertinentes, OpenSpec strict e diff-check. Evidência: 19/19 testes dos três arquivos focados e 68/68 testes de `gallery-editor.test.tsx` passaram (87 testes no total); o jsdom imprimiu somente o diagnóstico de navegação não implementada e não houve falha. ESLint terminou com 0 erros e 11 avisos existentes; `tsc --noEmit --incremental false` passou. O contrato de compra não foi alterado: `photographer_onboarding.py` deriva `can_buy_credits` sem exigir aceite, e `test_photographer_signup.py::test_progressive_profile_terms_and_checkout_identity_are_tenant_scoped` cobre compra antes do aceite. A tentativa de repetir esse teste backend não coletou por ausência local do pacote `mercadopago`; nenhuma dependência foi instalada. `openspec validate show-terms-before-photographer-upload --strict` e `git diff --check` foram executados após este registro.

## Registro para auditoria do release

- Em 28/11/2026, o proprietário aprovou `backend/app/photographer_terms_default.md` como texto final inicial dos Termos do fotógrafo para o lançamento, sujeito a futura edição pelo editor da Plataforma. Isso não comprova publicação: a interface consome somente texto/versão efetivamente publicados pela API; identidade validada do provedor, publicação versionada/reautenticada e registro do aceite continuam gates técnicos.
- A matriz `docs/release-integration-candidate-20261128.md` não está presente nesta branch isolada. A decisão foi registrada em `design.md`; a coordenação deve refletir a mesma evidência na matriz compartilhada ao integrar esta branch.

## Workflow follow-up

- Após revisão humana, sincronizar somente o requisito de interface efetivamente aceito à spec principal e arquivar esta change.
