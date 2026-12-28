## 1. Implementação

- [x] 1.1 Validar a origem e o tenant na solicitação e vincular a redefinição ao subdomínio.
- [x] 1.2 Orientar o preenchimento do segundo fator no formulário de redefinição.
- [x] 1.3 Validar emissão, isolamento entre tenants, resgate correto e compatibilidade.

## 2. Publicação e aceite

- [ ] 2.1 Integrar e publicar pelo fluxo protegido autorizado.
- [ ] 2.2 Verificar recuperação no próprio subdomínio com a conta de teste existente, mediante aceite operacional.

A regressão HTTP passou com contas novas e legadas em banco sintético. O teste confirma que o endereço reservado é recusado e passa a atender a recuperação assim que fica pronto, mesmo com o cadastro fechado. A solicitação para e-mail de outro tenant não gera entrega, e o resgate rejeita hostname e origem divergentes. A conta legada com TOTP exigiu código válido, e ambas as contas consumiram o token no próprio endereço.

Frontend local com 40 testes, ESLint e TypeScript aprovados. A compilação Webpack concluiu. O Turbopack local não resolveu o vínculo de dependências entre worktrees, e a saída standalone do Webpack relatou arquivos externos à raiz de tracing. A CI deverá validar o build padrão com dependências instaladas no runner.

A seleção de cadastro e segurança administrativa passou com 9 testes. Após acrescentar o cenário de liberação de endereço no mesmo tenant, a regressão de recuperação passou novamente nos dois casos. Publicação e aceite em produção permanecem pendentes.
