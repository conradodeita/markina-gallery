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

## 3. Entrada pelo portal público

- [x] 3.1 Disponibilizar o acesso e a recuperação por e-mail no modal do portal publicado.
- [x] 3.2 Emitir o link no subdomínio pronto de contas legadas e futuras a partir da origem do portal.
- [x] 3.3 Validar a interface e a emissão pelas duas origens, preservando isolamento e TOTP.

O complemento ao PR #578 passou em 11 testes de backend e 44 de frontend. Contas do portal e contas legadas foram verificadas com pedidos da origem pública e do subdomínio, preservação de resposta neutra, bloqueio de resgate em outro endereço e segundo fator quando ativo. O teste de interface confirmou que o modal funciona com o cadastro fechado. Ruff, ESLint, TypeScript, OpenSpec e o build local Webpack passaram. O build standalone local mantém o aviso de tracing por dependências ligadas de outra worktree, e o build padrão segue para a CI.

## 4. Preparação operacional

- [ ] 4.1 Vincular o executor protegido à CI, aos dois digests ARM64 e à topologia previamente publicada.
- [ ] 4.2 Preparar API, frontend e proxy com aliases privados, testar os contratos e preservar o tráfego, o worker, a VM e os recibos.

A execução 52276322059 recusou antes de criar candidatos. O diff entre o SHA de produto e a main contém os dois arquivos do convite de notificações já autorizados. O executor comparava as linhas em bytes retornadas pelo Git com uma lista de textos. A correção usa bytes na lista exata e expõe somente a fase da falha.

No ensaio pelo túnel privado, o proprietário confirmou o recebimento do e-mail e a redefinição de senha no próprio subdomínio da conta de teste, que não possui autenticador ativo. A exibição do convite de notificações não foi observada nesse ensaio. A orientação da tela passa a usar “site do seu estúdio”.
