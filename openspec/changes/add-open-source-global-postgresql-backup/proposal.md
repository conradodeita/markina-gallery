# Proposal

## Why

O Pick-your-Pic ainda precisa de um contrato implementável para cópia cifrada e recuperação do PostgreSQL global depois que a tentativa antiga baseada em Google Workspace foi aposentada. A prova sintética com Restic e Rclone demonstrou interoperabilidade local e restauração verificável, mas não cobre integração SaaS, destino externo, custódia de chave nem recuperação operacional.

## What Changes

- Definir uma capacidade de backup e recuperação do PostgreSQL global com Restic como formato/engine de snapshots e Rclone como transporte, sem criar outra engine de backup.
- Estender a operação do proprietário em `/admin/platform` para configurar e acompanhar o estado persistido e solicitar ações fixas. Por decisão do proprietário, somente `PlatformOwner` autenticado e reautenticado inicia/aprova; a UI usa worker e ledger global idempotente. Para `prepare_restore`, o worker dispara somente o workflow protegido fixo por uma GitHub App restrita ao repositório; o callback OIDC do próprio workflow vincula run/attempt e recibo sanitizado ao ledger. `unknown` não é repetido automaticamente e restore limita-se a alvo isolado, sem promoção automática.
- Cobrir a base PostgreSQL global de forma coerente e cifrada, com verificação de integridade e ensaio de restauração isolada. O backup inclui os dados presentes no banco, inclusive dados de todos os fotógrafos e registros sensíveis que estejam persistidos nele; não inclui bytes de fotos, arquivos `.env`, chaves de sistema ou volumes de mídia.
- Manter backup PostgreSQL, arquivo frio de mídia e objetos do Google Drive em raízes, identidades, chaves e políticas separadas. Pela decisão do proprietário, objetos Drive já existentes continuam no Drive sem migração automática; novos objetos Rclone de arquivo frio terão identidade explícita de provider. A proposta não altera a change #441 nem implementa o provider de mídia.
- Preservar operações protegidas, auditoria e estados sanitizados `unknown`/`unavailable`/`stale`; leituras comuns não consultam o destino remoto. Qualquer promoção futura só pode ser iniciada e confirmada pelo proprietário, depois de restore/rollback compatíveis validados isoladamente, inventário, backup do estado atual, manutenção e aceitação explícita do intervalo de perda RPO. Escritas posteriores ao snapshot não são mescladas por suposição; não há promoção automática nem downgrade de schema.
- Preparar um inventário operacional de capacidade estritamente somente leitura, disparado pelo canal protegido existente, para medir CPU/memória, filesystem e inodes do Docker root, recursos/portas concorrentes e saúde/versão do PostgreSQL antes de propor um ensaio temporário. A coleta não executa o ensaio nem declara capacidade suficiente automaticamente.
- Após restauração, impedir que workers reproduzam automaticamente efeitos externos até que filas e operações duráveis sejam reconciliadas; isso reutiliza os workers existentes e não cria uma nova fila.
- Aplicar ao backup global PostgreSQL a política diária já aprovada pelo proprietário: manter somente o snapshot global mais recente depois que sua cópia for relida e validada; só então remover os anteriores. Essa decisão substitui, para o backup global PostgreSQL, a política histórica de 7 diários/4 semanais/3 mensais. Não altera a retenção do arquivo frio de mídia. Destino e metas RPO/RTO são escolhas independentes da política de retenção.
- Registrar o destino global escolhido (`Pick-your-Pic Backups` em `Meu Drive`) e as metas RPO 24 h/RTO 8 h escolhidas pelo proprietário, ainda não medidas e sem SLA. As duas cópias do pacote de configuração ficam em `C:/Users/Conrado/Documents/Pick-your-Pic Backups` e numa subpasta própria dentro de `Meu Drive/Pick-your-Pic Backups`; a decisão vigente considera suficientes essas localidades e não exige uma terceira cópia física/offline. A custódia no Drive não pode conter credenciais em claro: cifragem e prova de recuperação do pacote nas localidades escolhidas ainda precisam ser comprovadas. A custódia não se confunde com o destino dos snapshots. Também permanecem provas de recuperabilidade da configuração e bootstrap protegido se a aplicação estiver indisponível.

## Capabilities

### New Capabilities

- `deployment-operations/global-postgresql-backup`: ciclo de backup cifrado e recuperação verificável da base PostgreSQL global usando Restic/Rclone, separado do armazenamento de mídia.

### Modified Capabilities

- `platform-admin/owner-console`: operação e recuperação do backup global pela interface autenticada existente do proprietário, com reautenticação, auditoria e estados de disponibilidade seguros.

## Impact

A change está em implementação local aprovada, incluindo o executor fixo e a integração inicial de scheduler/worker descrita nas tasks e na evidência. Essa autorização cobre código e provas sintéticas locais/CI; não pressupõe que migration tenha sido aplicada, configuração esteja ativa ou destino/remote Rclone estejam provisionados. Conforme atualização do coordenador em 28/11/2026, o consentimento Google dedicado `drive.file` foi concluído e o token está em configuração privada; `about.get` sob a mesma concessão retornou `permissionId` não vazio, sem registro do valor. A configuração Rclone ainda não tem `root_folder_id`; a tentativa de `rclone mkdir` foi bloqueada pela revisão automática antes da execução, sem motivo específico registrado. Nenhuma pasta/canário foi criado e o remote ainda não foi validado. Não reativa `platform_backup`, Google Picker ou a integração aposentada de Google Workspace. Não altera o domínio de jobs, catálogo, cobrança, fila ou mídia, nem cria uma fila nova; a recuperação exige suspender workers existentes até reconciliar operações. A evidência disponível limita-se a PostgreSQL sintético e Restic/Rclone sobre destino local; integração de produção, destino remoto, custódia independente da chave e recuperação operacional ainda exigem desenho e validação próprios.

Correção operacional de 02/12/2026: permitir o bootstrap isolado já previsto sem UUID de ledger quando o SaaS ainda não foi publicado. Preservar o callback obrigatório no caminho vinculado ao Console e todos os gates existentes; sem alteração de engine, alvo, schema, infraestrutura ou autorização de promoção.

Ajuste operacional de 02/12/2026: solicitar IDs Docker completos na descoberta do alvo isolado, preservando a validação e cleanup estritos. A correção permite reconhecer o próprio container criado pelo helper; não altera formato/engine do backup e reutiliza o snapshot verificado.

Na mesma correção, compatibilizar o timestamp RFC3339Nano com o Python 3.10 do host, mantendo a precisão de microssegundos já utilizada pela engine moderna. O snapshot e sua verificação anterior continuam válidos; o ensaio de restore utilizará o helper/engine pinados do novo SHA aprovado.
