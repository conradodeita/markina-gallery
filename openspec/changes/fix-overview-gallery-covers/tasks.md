# Tasks

## 1. Diagnóstico e contrato

- [x] 1.1 Confirmar revisão publicada e causa por leitura de código/labels, documentando escopo, dependência de carteira e contratos antes do código. Evidência inicial em design.md; web/API `d59ad966`, placeholder fixo e campo ausente reproduzíveis em fixtures.

## 2. API e entrega de imagem

- [x] 2.1 Projetar URL de capa nos até cinco registros recentes, com resolvedor vigente; validar capa pronta, ausente/arquivada, isolamento e ausência de leitura/geração de imagens no resumo por testes sintéticos. Evidência: 6 testes dirigidos aprovados, incluindo o contrato anterior atualizado; comando e escopo em validation.md.
- [x] 2.2 Adicionar escolha opcional de miniatura na prévia administrativa com fallback seguro; validar bytes/dimensões, default compatível, ausência/invalidade de arquivos, arquivo frio, autorização, isolamento, auditoria e headers por testes sintéticos. Evidência: regressão de tamanho falhou antes e 9 testes dirigidos passaram após a correção.

## 3. Cards da Visão geral

- [x] 3.1 Renderizar capa com carregamento lazy/async, área reservada e fotografia integral; validar imagem, loading, ausência, erro isolado e preservação de métricas, carteira e atalhos sem consultas extras em testes de componentes. Evidência: 17 testes da página aprovados, incluindo três contratos novos e os estados de storage/carteira existentes.

## 4. Validação integrada e revisão

- [x] 4.1 Executar regressões relevantes, lint backend/frontend, typecheck, build e validação OpenSpec estrita; revisar diff/segredos, manutenção proporcional e compatibilidade com a base de produção, documentando comandos, resultados e limites em validation.md. Evidência: 69 testes backend, 34 frontend; Ruff, ESLint (zero erros), TypeScript/build, OpenSpec estrito e diff check aprovados. Base verificada `d59ad966`; integração com main/carteira e aceite de produção não presumidos.

## 5. Preparação da revisão

- [x] 5.1 Conferir main/CI atuais e compatibilidade textual da proposta, executar gates pré-push e registrar commit estritamente relacionado; verificar diff e ausência de arquivos alheios. Commit `8a65f1a1`, `ci_local.py` aprovado, merge-tree sem conflitos com main `3cb1b61a`; somente 12 arquivos relacionados.
- [x] 5.2 Publicar somente a branch de trabalho e obter CI do SHA exato; abrir PR draft para revisão e conferir seus checks, sem merge ou deploy. Evidência: PR draft #514, head `8a65f1a1561aa106f2f6adc5e6b899dd76cf579c`, CI `47689475444` concluída com sucesso; quatro shards backend, frontend, qualidade, imagens ARM64/AMD64, OpenSpec, Gitleaks e agregadores aprovados.

## Workflow follow-up

- Revisão humana e decisão explícita de integração com a candidata da carteira antes de merge/publicação.
- Publicação e verificação autenticada de produção somente após autorização específica, com inventário, plano de impacto zero e rollback compatível.
- Sincronizar specs e arquivar somente após revisão humana; não tratar validação local como publicação ou medição de latência de produção.
