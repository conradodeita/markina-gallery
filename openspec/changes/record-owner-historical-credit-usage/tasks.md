# Tasks

## 1. Apuração e contrato

- [x] 1.1 Rastrear a fonte, a elegibilidade, a taxa e o corte histórico usando código e fixtures. Registrar o que a origem permite contar e conferir o procedimento publicado de conversão e concessão.
- [x] 1.2 Implementar e testar a abertura informativa idempotente e o bloqueio transacional quando houver saldo anterior diferente de zero, com PostgreSQL sintético e dois tenants. Evidência: o ensaio PostgreSQL 17.11 conferiu rollback, repetição, deduplicação, cadastro sem confirmação, exclusão de capa, saldo zero e grants separados. O contêiner temporário foi removido.

## 2. Créditos e permissões

- [x] 2.1 Exibir o histórico informativo junto ao extrato e o saldo próprio inicial como `0,00`. Evidência: testes da tela e da API verificaram o resumo privado e o saldo zero. O ensaio bloqueou o upload sem saldo, concedeu 1 crédito explicitamente e consumiu 1 em um upload novo. O Console atualiza a carteira após o retorno bem-sucedido da concessão.
- [x] 2.2 Provar concessões pelo proprietário para si e para outro tenant, rejeição de tentativa por fotógrafo comum e preservação do checkout vigente. Evidência: 9 testes de backend com PostgreSQL 17.11 sintético, 23 testes de UI, Ruff, ESLint dirigido, typecheck integrado e build Next.js 16.4.5 com Turbopack concluídos. A revisão manteve a concessão existente como ponto único de autorização e confirmou que o histórico informativo não cria movimento de crédito.

## 3. Validação operacional

- [x] 3.0 Vincular o ensaio protegido ao ID completo aprovado e provar recusa antes da leitura de outro dump quando o índice muda. Evidência local: 107 testes de backup e restore aprovados, 1 skip, 95 testes de suporte aprovados, 3 skips, políticas Bash/workflow e OpenSpec estrito. O agendamento remoto depende da integração e da CI deste guard.

- [ ] 3.1 Revalidar evidências no SHA candidato, preparar inventário protegido e plano operacional com backup recuperável e autorização específica, em conjunto com a tarefa 3.3 de `use-finite-owner-credits`.
- [ ] 3.2 Na janela autorizada, aplicar e verificar saldo zero, resumo informativo único, permissões, integridade do histórico e ausência de impacto em terceiros. Registrar evidência sanitizada.
- [ ] 3.3 Após a entrega verificada, inventariar e remover somente arquivos temporários e recursos sintéticos de teste identificados no Oracle. Conferir saúde e espaço após a limpeza e preservar dados e mídias reais, backups, recibos e recursos necessários para rollback.
