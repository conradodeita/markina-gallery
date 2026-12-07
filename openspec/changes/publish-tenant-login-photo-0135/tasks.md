## 1. Preparação

- [x] 1.1 Implementar e testar o executor exato 0134 → 0135. Quinze testes aprovados incluindo uma expansão em PostgreSQL descartável, preservação de linha, recusa de reaplicação, rollback provocado antes do commit e testes do executor histórico.
- [ ] 1.2 Implementar pacote ARM64, inventário, execução e recuperação protegidos.
  - PR #521 integrado em 3b96ddb5, CI push/main 47857231581 verde. Build ARM64 47866326936 concluído, artifact 16082045154. Stage e inventário técnico implementados sob revisão do ambiente production. A validação do par, do stream e da observação passou em 15 testes e 15 subtests, além de Ruff, YAML/Bash e OpenSpec strict. A observação precisa ser complementada pela prova de recuperação e pelo executor autorizado da troca antes da aplicação de 0135.
- [ ] 1.3 Ensaiar compatibilidade e publicar suporte para revisão e CI.

## 2. Janela

- [ ] 2.1 Confirmar snapshot e compatibilidade, obter aprovação protegida, migrar, publicar e verificar.
