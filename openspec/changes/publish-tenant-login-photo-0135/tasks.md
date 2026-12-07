## 1. Preparação

- [x] 1.1 Implementar e testar o executor exato 0134 → 0135. Quinze testes aprovados incluindo uma expansão em PostgreSQL descartável, preservação de linha, recusa de reaplicação, rollback provocado antes do commit e testes do executor histórico.
- [x] 1.2 Implementar pacote ARM64, inventário, execução e recuperação protegidos.
  - PR #521 integrado em 3b96ddb5, CI push/main 47857231581 verde. Build ARM64 47866326936 concluído, artifact 16082045154. Stage e inventário técnico implementados sob revisão do ambiente production. A validação do par, do stream e da observação passou em 15 testes e 15 subtests, além de Ruff, YAML/Bash e OpenSpec strict. A observação precisa ser complementada pela prova de recuperação e pelo executor autorizado da troca antes da aplicação de 0135.
  - PR #522 integrado em 3cd313a5. CI push/main 47873995582 passou. Stage 47879437178 confirmou importação e peers preservados. Inventário 47879710831 atestou schema 0134, modelagem de API/web e 76 peers, com fingerprint b0630988ef6c1454bd956efc806e312308e0a2d0c6cfd9a52754a5c0096ef7b2. Não houve troca de serviços.
  - Executor final liga o backup verificado à expansão e à troca, com recuperação separada. 28 testes sintéticos de ordenação, recusa, recuperação, inventário, journal e Docker aprovados em Linux isolado. Ruff aprovado. O fingerprint antigo não é o fingerprint da publicação, que inclui o worker e a configuração de backup.
- [ ] 1.3 Ensaiar compatibilidade e publicar suporte para revisão e CI.

## 2. Janela

- [ ] 2.1 Confirmar snapshot e compatibilidade, obter aprovação protegida, migrar, publicar e verificar.
