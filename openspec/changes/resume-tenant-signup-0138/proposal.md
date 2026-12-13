## Why

A primeira publicação 0138 aplicou a expansão e falhou no aceite da API. A recuperação restaurou os serviços e manteve a revisão 0138. O perfil original exige 0137 para publicar. É necessário retomar a publicação a partir do estado recuperado.

## What Changes

- Especificar uma nova execução protegida para o produto já aprovado, vinculada ao inventário atual e ao journal da recuperação.
- Validar a transição API → web quando a primeira sonda HTTP expira, mantendo um limite total e verificações de saúde independentes.
- Vincular a prova das imagens exatas ao manifesto original. A decisão sobre como atestar a origem do manifesto requer revisão antes de alterar a cadeia de verificação.

## Capabilities

### Modified Capabilities

- `deployment-operations` — Publicação protegida do cadastro no schema 0138 após recuperação.

## Impact

Publicador protegido, inventário, journal e testes focados. Sem alteração no produto, dados, migrações ou políticas dos outros publicadores. A proposta não altera código funcional legado.
