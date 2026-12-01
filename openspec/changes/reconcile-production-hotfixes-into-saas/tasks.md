# Tasks
- [x] 1.1 Conferir fontes/specs e portar locks de API/worker/onboarding/créditos e política de restart, preservando isolamento e backup. Evidência: validation.md, 6 contratos de mídia e 14 cenários PostgreSQL.
- [x] 1.2 Portar feedback/contagem de upload e regressões existentes. Evidência: validation.md, conjunto frontend com 85 testes aprovados.
- [x] 2.1 Portar filtros financeiros de API/frontend e regressões, preservando contratos anteriores. Evidência: validation.md, 23 testes backend e conjunto frontend aprovados.
- [x] 3.1 Validar contratos direcionados e concorrência PostgreSQL quando aplicável; registrar limites/evidência e refatoração proporcional. Evidência: validation.md, 137 testes distintos, build isolado com fontes idênticas e lints aprovados; limites operacionais documentados.
- [ ] 3.2 Revisar diff/segredos/OpenSpec e publicar PR; conferir CI do SHA exato.
- [ ] 3.3 Integrar após autorização humana e atualizar a fila de reconciliação; não declarar deploy nem arquivo/sync das changes originais.

- [x] 3.4 Provar compatibilidade do porte com proprietário em carteira finite, concessão própria e consumo, mantendo a integração use-finite-owner-credits como dependência explícita; não simular que a main já converteu a política. Evidência: validation.md, regressão final aprovada incluindo recusa sem saldo e autoridade global.
