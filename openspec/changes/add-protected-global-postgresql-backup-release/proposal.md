# Proposal

## Why

O fluxo vigente de produção é API/web-only e recusa migrations, alterações de Docker/Compose e workers. A integração do backup PostgreSQL global contém exatamente essas superfícies; sem um contrato de release separado, o gate atual deve continuar recusando o candidato.

## What Changes

- Propor uma unidade de release protegida, vinculada a SHA/CI/inventário, para publicar a capacidade de backup global sem ampliar o release API/web existente.
- Definir a ordem explícita das migrations `20261127_0127` → `20261128_0128` → `20261128_0129`, das imagens imutáveis e do target `backup-worker`, incluindo compatibilidade e recuperação sem downgrade inseguro.
- Manter a rotina de backup inativa até que os gates próprios de destino, custódia, capacidade e ensaio estejam satisfeitos; separar publicação de código de ativação operacional.
- Registrar a autorização do proprietário para restore isolado somente em desenvolvimento/testes locais: usar o snapshot validado mais recente sem fallback, remover recursos e recibos transitórios imediatamente e preservar somente o registro operacional mínimo sanitizado. Essa autorização não cobre host, deploy, migration operacional ou Drive real.
- Preservar o workflow `production-app-compose-bridge-install` como canal de suporte/inventário, sem convertê-lo implicitamente em deploy da aplicação.
- Não alterar allowlists, workflows, imagens, banco ou produção nesta proposta. A arquitetura sugerida é para revisão; nenhum release está autorizado.

## Capabilities

### New Capabilities

### Modified Capabilities

- `deployment-operations`: especificar o release protegido do pacote global PostgreSQL com schema e worker, separado do contrato API/web.

## Impact

Escopo potencial de implementação: workflow/classificador e helpers de release, `backend/Dockerfile`, `docker/docker-compose.yml`, as migrations e os serviços do backup global, testes de política/compatibilidade e documentação de rollback. A proposta exige manter exatos o escopo, o SHA e os artefatos; execução de migrations, acesso ao host, alteração de credenciais e ativação em produção permanecem gates operacionais próprios.
