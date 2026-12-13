# Proposal

## Why

A correção do cadastro e a grade de ícones do PR #550 passaram pela CI na main, no SHA `477e0c3b6acb444b2808e12d845fb95f1e777717`. A produção já usa a revisão `20261211_0137`. O fluxo convencional continua ancorado numa base anterior à expansão, a ponte rejeita o inventário de contêineres atual e o fluxo legado de adoção está limitado à revisão 0126.

O contrato da API em produção recusa os novos identificadores de ícones. Retornar a essa API após gravar esses valores pode impedir uma edição posterior, mesmo quando o proprietário pretende mudar outro campo do pacote.

## What Changes

- Preparar um canal protegido para publicar o delta exato do PR #550 sobre o runtime 0137, com candidatos derivados das imagens ativas e inventário verificável.
- Atualizar API e frontend em ordem e ensaiar a recuperação após a troca parcial e após a gravação de novos ícones.
- Exigir testes sintéticos do cadastro, catálogo, compra e autorização antes de solicitar a janela de produção.

## Capabilities

### Modified Capabilities

- `deployment-operations` recebe o contrato de publicação do editor no schema 0137.

## Impact

O escopo operacional inclui a troca de API e frontend e a verificação da entrada existente em `markina.pickyourpic.com.br` por Nginx em `127.0.0.1:8080`. A troca pode interromper requisições em andamento. O schema, os dados, as credenciais, as filas, as configurações e os serviços fora da troca devem ser preservados. A implementação do perfil requer revisão do desenho. A execução em produção requer inventário atualizado e autorização específica.
