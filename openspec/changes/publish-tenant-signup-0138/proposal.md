# Proposal

## Why

O checkbox desenvolvido no PR #553 requer a revisão de banco 0138. O endereço público do proprietário ainda depende da regra de conta única em produção. A publicação precisa preservar esse endereço e manter o cadastro fechado até a prontidão operacional.

## What Changes

- Preparar um perfil de publicação protegido para a expansão 0137 → 0138 e o par API/web do cadastro.
- Preparar uma operação protegida e auditada para vincular `markina.pickyourpic.com.br`, endereço já atendido, ao tenant do proprietário atual com o estado ativo.
- Reusar o canal, os mecanismos de integridade e as provas aplicáveis. Validar somente a transição, o vínculo, a saúde do produto e a recuperação do candidato.
- Publicar o checkbox fechado. A configuração de canais, o ensaio pré-tenants e a abertura pública continuam nas etapas aprovadas das changes de cadastro e piloto.

## Capabilities

### New Capabilities

### Modified Capabilities

- `deployment-operations` — publicação protegida da revisão 0138 e preservação operacional do endereço legado antes de ampliar o número de tenants.

## Impact

- API, frontend e migration da change `control-public-tenant-signup`. O inventário determinará os escritores envolvidos e preservará workers, filas, proxy, volumes e serviços alheios.
- O vínculo usa os campos existentes do tenant proprietário e o histórico de auditoria da plataforma. As URLs atuais continuam com o mesmo hostname.
- Implementação local, integração, publicação e vínculo de produção passam pelas aprovações aplicáveis ao respectivo passo.
