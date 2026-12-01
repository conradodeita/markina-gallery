# Fila de reconciliação do próximo candidato — 01/12/2026

## Hotfixes integrados na main

PR #469 integrada com autorização do proprietário em `64f58dd6d1f4644c6d44d6932a8b08ad22707f68`, preservando branches/worktrees de origem. HEAD revisado `932554253ebde4f196e822c6d2730f2e24f118d0`, CI #1597/run 46720017969 aprovado. Evidência detalhada em `../reconcile-production-hotfixes-into-saas/validation.md`.

CI pós-merge da main também aprovado: run `46728460743`, SHA `64f58dd6d1f4644c6d44d6932a8b08ad22707f68`, confirmação em 01/12 às 17:03 BRT. Manter evidência separada da CI da PR e de qualquer bundle/inventário B1 futuro.

- Upload: locks de admissão e processamento, galeria antes de pasta nas duas transações, rollback de transação inválida, restart do worker, feedback único legado unmetered e contagem por envio confirmado. Não inclui patchers de baselines antigas nem reenvio da foto histórica receiving.
- Financeiro: seleções abertas separadas de pedidos e segregação dos meios/provedores na listagem, interface e CSV; sem mutação de estados financeiros.
- A implementação completa de `use-finite-owner-credits` permanece uma frente separada obrigatória. O proprietário SHALL consumir como qualquer Tenant, inclusive na recuperação fria, com concessão própria auditada. A regressão do porte provou carteira finite, débito, recusa com saldo zero e autoridade global; não converteu a carteira real nem integrou essa frente por inferência.

## Gates obrigatórios antes da publicação

1. Partir de main contendo o merge acima; não reconstruir candidato a partir de imagens/branches antigas. Atualizar paths/blobs e gates do bundle para o SHA candidato final.
2. Revalidar runtime/recibos protegidos: os snapshots históricos dos hotfixes não provam estado atual. Preservar comportamento dos três componentes sem presumir que compartilham revisão.
3. Conferir o proprietário finite junto de W1, sem isenção de upload/recuperação pelo papel PlatformOwner. Conversão da carteira real exige backup recuperável, preflight e autorização própria.
4. Fechar os gates B1 de modelos efetivos, drenagem/quiescência, compatibilidade/schema, custódia e backup/restore operacionais. A aprovação de merge #469 não autoriza deploy, migrations, mudança de Env ou operação financeira.
5. Manter pendências históricas de estabilidade/aceite das changes originais; sync/arquivo dependem de revisão humana. Não declarar todos os deadlocks erradicados.

O inventário de writers anterior registra os hotfixes como adiados por refletir o instante da coleta. Esta fila atualiza o estado de integração do código; não reescreve a evidência histórica nem o runtime observado.
