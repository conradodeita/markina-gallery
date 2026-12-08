## Why

Os perfis de publicação existentes vinculam a troca de API e web a schemas ou migrations anteriores, ou não incluem o indexador facial. A correção do PR #525 depende dos três serviços compatíveis em produção no schema 0135.

## What Changes

- Preparar o índice com os mesmos pesos e dependências e os hunks do PR que foram comprovados sobre a fonte ativa.
- Verificar candidatos ARM64 e atualizar indexador, API e web nessa ordem, vinculando arquivo, revisão, configuração efetiva e inventário à publicação protegida.

## Capabilities

### New Capabilities

- `deployment-operations/public-upload-release`: publicação coordenada do hotfix no schema 0135.

## Impact

A troca usa os recursos, volumes, portas e schema já conferidos. O perfil tem autorização e recuperação limitadas aos três papéis do hotfix.
