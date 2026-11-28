## 1. Inventário e contrato

- [ ] 1.1 Mapear consumidores de `unmetered`, `owner_exempt`, concessão, checkout e UI; registrar efeitos sobre histórico real e compatibilidade.
- [ ] 1.2 Fixar preflight e procedimento de conversão com falha fechada, rollback e separação de autorização operacional.

## 2. Implementação local

- [ ] 2.1 Implementar conversão aditiva segura para carteira finita do proprietário, sem saldo artificial nem débitos retroativos; cobrir identidade ambígua e operações ativas.
- [ ] 2.2 Ajustar concessão manual, saldo, upload e bloqueio de checkout próprio; preservar outros tenants e operações históricas.
- [ ] 2.3 Ajustar recuperação fria para cobrar novos pedidos e preservar snapshots isentos antigos, retry e replay.
- [ ] 2.4 Atualizar UI do proprietário para saldo numérico, concessão manual própria e orientação para saldo insuficiente.

## 3. Validação e release

- [ ] 3.1 Testar com PostgreSQL sintético dois tenants, legado unmetered, conversão, operações em aberto, idempotência, upload e recuperação; provar que saldo próprio zerado não afeta `PlatformOwner`, a Plataforma nem ações globais em outros tenants; executar testes dirigidos, lint, typecheck e build afetados.
- [ ] 3.2 Integrar com o candidato de lançamento, revisar diff e código substituído e repetir gates no SHA combinado.
- [ ] 3.3 Após revisão humana, inventário e autorização operacional específica, ensaiar a conversão no servidor e validar saldo, histórico, rollback e ausência de impacto em terceiros. Não marcar por teste local.
