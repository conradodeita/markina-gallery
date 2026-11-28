# Preflight e conversão da carteira do proprietário

Data: 28/11/2026. Procedimento para implementação e ensaio sintético. A aplicação no servidor exige inventário protegido do candidato exato, backup validado e autorização operacional separada. Nenhum dado real foi consultado ou alterado nesta change.

## Pré-condições de release

1. Fixar SHA de código, revisões Alembic e configuração do candidato; concluir CI, revisão humana, build e preflight do servidor para esse SHA. Confirmar backup global recuperável, estado anterior saudável e plano de impacto zero.
2. Em leitura protegida, resolver exatamente um `PlatformOwner` singleton, um membership `TenantAdmin` ativo e um tenant ativo para esse usuário. Conferir que a carteira pertence a esse tenant e está `unmetered`. Ausência, ambiguidade, tenant suspenso ou modo inesperado resultam em NO-GO.
3. Registrar contagens e estados, sem conteúdo de clientes: movimentos do ledger, saldo algébrico, compras do tenant próprio, reservas/alocações de crédito, uploads em progresso, operações de mídia e pedidos de recuperação fria, inclusive isentos; comparar `unknown`, `queued`, `processing`, `reserved`, `reconciliation_required` e leases. Qualquer operação que possa atravessar a transição sem contrato imutável comprovado resulta em NO-GO até conciliação. Não resolver o estado por inferência.
4. Conferir que cada pedido antigo isento tem `owner_exempt=true`, `fee_credits_snapshot=NULL` e reserva `exempt`, e que o código candidato consome/reexecuta esse snapshot sem depender de `wallet.mode` atual. Inventariar pedidos falhos elegíveis a retry e compras históricas. Qualquer inconsistência resulta em NO-GO.
5. Conferir que o saldo derivado do ledger é não negativo e que nenhuma reserva ativa não contabilizada o altera. Não inserir saldo inicial artificial; a primeira concessão para a carteira própria será explícita, reautenticada e auditada, após a conversão.

## Transação de conversão proposta

- O executor operacional deverá revalidar as pré-condições sob transação e lock da linha `tenant_credit_wallet`, com timeout curto. A leitura externa anterior é diagnóstico, não substitui a guarda transacional. Não usar e-mail, `LIMIT 1` ou seleção por posição para identificar o tenant.
- O procedimento interno `backend/app/owner_wallet_conversion.py` exige sinal explícito de quiescência dos novos uploads e SHA de 40 caracteres. O sinal é uma guarda exigida do operador autorizado, **não** uma prova autônoma de quiescência; o preflight operacional precisa comprová-la antes da chamada. O procedimento não possui rota nem executa commit.
- Trocar somente `mode='unmetered'` por `mode='finite'` da carteira própria resolvida. O registro `audit_event` usa o identificador de solicitação como chave única e guarda ator, tenant, SHA e hash de evidência sanitizada de modo, saldo e contagens das guardas; o relatório de preflight separado guarda as contagens sem dados pessoais. Replay com o mesmo identificador e SHA aceita apenas carteira finita e auditoria correspondente. Não atualizar fotos, clientes, pedidos ou entradas históricas. A proposta exige um procedimento aditivo; nenhuma migration de dados automática faz a conversão.
- Revalidar imediatamente o saldo calculado como zero ou valor derivado comprovado do ledger, a ausência de novas reservas, a permanência do acesso global à Plataforma e a possibilidade de conceder créditos pelo fluxo normal. Se qualquer guarda falhar antes do commit, rollback da transação inteira.
- A troca de modo não inicia checkout, recuperação, upload, cobrança ou concessão. Cada operação posterior conserva seus próprios gates e recibos.

## Rollback e limites

- Antes do commit da conversão, rollback transacional deixa `unmetered` intacto. Depois do commit, não inverter cegamente para `unmetered`: novos grants, reservas, consumos ou recuperações podem existir. Congelar novas operações do tenant próprio pelo fluxo operacional aprovado, inventariar o ledger e decidir compensação documentada por operação; não apagar ou editar entradas append-only.
- Se ainda não houve operação financeira nova, a reversão do modo requer guarda transacional equivalente, registro auditável e autorização operacional própria. Se houve, manter modo finito e corrigir a falha no código ou reconciliar as operações com evidência, preservando dados reais. O rollback de serviços para uma versão que não entende pedidos históricos após conversão é NO-GO.
- Nenhuma restauração do banco ativo, migration, deploy, limpeza ou alteração do servidor está autorizada por este documento. Ensaios usam PostgreSQL e dados sintéticos isolados.

## Gates de aceite

- Testes PostgreSQL sintéticos devem provar identidade ausente/ambígua, operação em aberto, saldo histórico, idempotência, conservação de pedido `owner_exempt` antigo e cobrança apenas de pedido novo; saldo zero não altera `PlatformOwner`, grants de outro tenant nem demais rotas globais.
- O preflight do servidor deve retornar somente diagnóstico sanitizado e decisão GO/NO-GO; não imprimir cliente, foto, telefone, token, credencial, URL de mídia ou conteúdo de pedido.
