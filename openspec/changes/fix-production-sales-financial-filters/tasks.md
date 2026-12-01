## 1. Delimitação

- [x] 1.1 Isolar worktree, conferir instruções/specs e reproduzir a causa pelos contratos: seleções exigem financial_status=None; filtro de provedor não distingue meios Mercado Pago. Inventário em design.md.
- [x] 1.2 Registrar regressões sintéticas para seleções, origem/meio, CSV e filtros combinados; comprovar falha anterior. Evidências em validation.md.

## 2. Implementação

- [x] 2.1 Implementar critérios opcionais de leitura na API e validar regressões/compatibilidade/isolamento. 18 testes focados e regressão A/B adicional passaram.
- [x] 2.2 Atualizar seletores e serialização de filtros da interface; validar filtros, limpeza, CSV e critérios combinados. 53 testes administrativos passaram no conjunto das execuções, sem alteração funcional entre elas.

## 3. Validação e produção

- [x] 3.1 Revisar diff e refatoração proporcional; executar lint, typecheck, testes relevantes e OpenSpec strict, com evidências. Lints, TypeScript, build e diff-check passaram.
- [x] 3.2 Comprovar fontes/runtime atuais, preparar imagens e operador restrito com rollback e smoke isolado; apresentar inventário/portas/plano antes de operação. Baselines, pacote, smoke e prepare comprovados em validation.md.
- [x] 3.3 Publicar somente API/web sob autorização de 01/12/2026, conferir saúde/configuração/outros serviços e registrar recibos. Ambas saudáveis, contrato bruto e IDs dos demais containers preservados; recibo em validation.md.
- [x] 3.4 Registrar resultado e limitações de validação visual autenticada sem alterar dados financeiros reais; manter revisão humana e futura integração pendentes. Navegador autenticado confirmou 30 seleções abertas e os três meios separados, sem ações financeiras.
> Reconciliação SaaS em 01/12/2026: as tarefas marcadas neste documento são evidência da publicação histórica isolada, não da nova candidata. O porte sobre 39c32662, sua PR e seus gates são acompanhados em `reconcile-production-hotfixes-into-saas/validation.md`. Sincronização e arquivo continuam sujeitos à revisão humana.
