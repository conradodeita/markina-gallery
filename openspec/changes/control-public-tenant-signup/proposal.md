# Proposal

## Why

O fluxo de cadastro já verifica o e-mail, define a senha e cria o tenant e sua carteira inicial. Em produção, o portal ainda depende de um bloqueio próprio de provas locais. O proprietário precisa controlar a abertura global em Configurações e poder fechar o cadastro depois da liberação operacional.

## What Changes

- Exibir ao proprietário, no card **Funcionalidades** de **Configurações**, o checkbox **Permitir cadastro de novos tenants** e o estado efetivo do portal. Salvar a decisão global com reautenticação e auditoria.
- Liberar o cadastro público somente com autorização operacional e configuração pronta. Instalações atualizadas começam fechadas. Quando o proprietário fechar o cadastro, a API impede novas candidaturas e a conclusão das pendentes. Contas já criadas seguem operando normalmente.
- Reusar o portal existente, Turnstile, verificação por OTP, senha, retenção e provisionamento do tenant. Liberar a recuperação por e-mail já aprovada, com autorização de produção própria. O checkbox afeta o ingresso e preserva a recuperação de contas elegíveis.
- Validar o controle novo de forma focada e relacionar as evidências aceitas de onboarding, multitenancy e recuperação. Executar em produção somente as provas de abertura ainda aplicáveis e sem evidência válida, com autorização própria.

## Capabilities

### New Capabilities

### Modified Capabilities

- `platform-admin/owner-console` — controle global de abertura e fechamento pelo proprietário, acessível também pelo card Funcionalidades.
- `photographer-onboarding` — comportamento do cadastro público em produção, pendências e preservação das contas existentes quando a configuração muda.

## Impact

- Página administrativa de Configurações, API do console do proprietário e API pública existente de cadastro.
- PostgreSQL recebe configuração global aditiva, iniciada fechada e gravada juntamente com a auditoria.
- A abertura pública depende das evidências de operação e da autorização já exigidas por `add-photographer-signup-portal` e `add-small-multi-photographer-pilot`. A publicação da mudança e o primeiro ensaio em produção seguem o fluxo protegido existente.
