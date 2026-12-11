# Proposal

## Why

Os interruptores de origem da foto facial foram integrados no PR #541 e a CI da main `a5afe4a7c166844be395d167cbe0c8aa18c974d7` passou. O produto ainda não está publicado: a expansão aditiva `20261209_0136` e a atualização de API/web precisam de um caminho protegido que preserve as buscas em funcionamento e as correções faciais já instaladas.

## What Changes

- Preparar um canal manual específico para inventário, artefatos, expansão `0135 → 0136`, troca somente de API/web e recuperação por identidade, com SHA/CI/fingerprint e aprovação operacional separados.
- Propor uma exceção estritamente limitada à expansão 0136 na regra genérica de parada de escritores. Workers faciais, gerais e RawTherapee permanecem em execução, com as mesmas imagens, configurações e limites; a implementação depende de comprovação sintética de compatibilidade e de aprovação desta exceção.
- Impor limites curtos e explícitos para locks/DDL; contenção ou incompatibilidade impedem a expansão, sem encerrar sessões ou buscas. Os valores serão medidos no ensaio e apresentados antes da autorização de produção.
- Preparar candidatos antes da troca, provar a preservação do runtime facial efetivo e reter os contêineres originais. Uma eventual pausa de API/web precisa ser medida, informada e autorizada; não presumir disponibilidade contínua da interface.
- Isolar os manifestos por produto e revisão de suporte, seguindo o mesmo vínculo das imagens candidatas. Preservar o manifesto legado no caminho original e limitar sua leitura como artefato válido à revisão registrada nele.
- Recuperar somente API/web, mantendo o schema expandido e as preferências; nunca executar downgrade, restauração de banco ou cancelamento de buscas neste canal.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `deployment-operations`: publicação protegida dos interruptores faciais em 0136 e exceção específica à parada de escritores, condicionada a compatibilidade comprovada e autorização humana. As demais migrations continuam sob a regra vigente.

## Impact

Scripts/testes operacionais, workflow manual dedicado e recibos OpenSpec. Reutilizar os mecanismos existentes de lock, identidade, fingerprint, journal e backup verificado quando compatíveis, sem afrouxar publicadores históricos 0135. Nenhuma alteração de produto, motor, modelos, dependências, capacidade, retenção ou permissões. A aprovação da proposta autoriza apenas implementação e ensaios locais/CI; operações no host, migration e deploy exigem inventário atual e autorização próprios. Não há limpeza de código funcional elegível nesta fase documental.

## Non-goals

Atualizar ou parar workers; desabilitar preferências de qualquer tenant durante a publicação; gerar buscas com dados reais como teste; alterar segredos, infraestrutura compartilhada, proxy de terceiros ou o lote de upload anterior; sincronizar/arquivar specs de comportamento ainda não publicado.
