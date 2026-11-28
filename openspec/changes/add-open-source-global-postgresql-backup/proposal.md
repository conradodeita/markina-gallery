# Proposal

## Why

O Pick-your-Pic ainda precisa de um contrato implementável para cópia cifrada e recuperação do PostgreSQL global depois que a tentativa antiga baseada em Google Workspace foi aposentada. A prova sintética com Restic e Rclone demonstrou interoperabilidade local e restauração verificável, mas não cobre integração SaaS, destino externo, custódia de chave nem recuperação operacional.

## What Changes

- Definir uma capacidade de backup e recuperação do PostgreSQL global com Restic como formato/engine de snapshots e Rclone como transporte, sem criar outra engine de backup.
- Estender a operação do proprietário em `/admin/platform` para configurar e acompanhar o estado persistido e solicitar as ações fixas de cópia, verificação e preparação de recuperação. Por decisão do proprietário em 28/11/2026, somente `PlatformOwner` autenticado e reautenticado inicia/aprova essas ações; a UI usa o worker existente e um ledger global separado do ledger de pedidos e do recibo diário. A execução é idempotente, não repete automaticamente resultado `unknown` e restaura somente para alvo isolado, sem promoção automática. A UI SaaS será a interface operacional normal; Backrest poderá ser avaliado apenas como ferramenta interna opcional, sem UI/API pública ou dependência de uma segunda interface.
- Cobrir a base PostgreSQL global de forma coerente e cifrada, com verificação de integridade e ensaio de restauração isolada. O backup inclui os dados presentes no banco, inclusive dados de todos os fotógrafos e registros sensíveis que estejam persistidos nele; não inclui bytes de fotos, arquivos `.env`, chaves de sistema ou volumes de mídia.
- Manter backup PostgreSQL, arquivo frio de mídia e objetos do Google Drive em raízes, identidades, chaves e políticas separadas. Pela decisão do proprietário, objetos Drive já existentes continuam no Drive sem migração automática; novos objetos Rclone de arquivo frio terão identidade explícita de provider. A proposta não altera a change #441 nem implementa o provider de mídia.
- Preservar operações protegidas, auditoria, estados sanitizados `unknown`/`unavailable`/`stale` e validação por restauração antes de qualquer promoção. Uma leitura comum da página não consulta o destino remoto.
- Preparar um inventário operacional de capacidade estritamente somente leitura, disparado pelo canal protegido existente, para medir CPU/memória, filesystem e inodes do Docker root, recursos/portas concorrentes e saúde/versão do PostgreSQL antes de propor um ensaio temporário. A coleta não executa o ensaio nem declara capacidade suficiente automaticamente.
- Após restauração, impedir que workers reproduzam automaticamente efeitos externos até que filas e operações duráveis sejam reconciliadas; isso reutiliza os workers existentes e não cria uma nova fila.
- Aplicar ao backup global PostgreSQL a política diária já aprovada pelo proprietário: manter somente o snapshot global mais recente depois que sua cópia for relida e validada; só então remover os anteriores. Essa decisão substitui, para o backup global PostgreSQL, a política histórica de 7 diários/4 semanais/3 mensais. Não altera a retenção do arquivo frio de mídia. RPO/RTO e o destino remoto continuam decisões separadas.
- Registrar o destino global escolhido (`Pick-your-Pic Backups` em `Meu Drive`) e as metas RPO 24 h/RTO 8 h escolhidas pelo proprietário, ainda não medidas e sem SLA. Para custódia recuperável da chave Restic e configuração Rclone, o proprietário escolheu duas localidades: `C:/Users/Conrado/Documents/Pick-your-Pic Backups` e `Meu Drive/Oracle-Production-Backups/Pick-your-Pic`. O mecanismo de proteção da cópia no Drive e a prova de recuperação sem revelar segredos continuam pendentes; esses arquivos não foram acessados nem criados por esta proposta. A custódia não se confunde com o destino global de backup. Também permanecem provas sobre identidade/permissões efetivas da conta Rclone, bootstrap protegido se a aplicação estiver indisponível e autorização separada para eventual substituição do banco de produção.

## Capabilities

### New Capabilities

- `deployment-operations/global-postgresql-backup`: ciclo de backup cifrado e recuperação verificável da base PostgreSQL global usando Restic/Rclone, separado do armazenamento de mídia.

### Modified Capabilities

- `platform-admin/owner-console`: operação e recuperação do backup global pela interface autenticada existente do proprietário, com reautenticação, auditoria e estados de disponibilidade seguros.

## Impact

A change está em implementação local aprovada, incluindo o executor fixo e a integração inicial de scheduler/worker descrita nas tasks e na evidência. Essa autorização cobre código e provas sintéticas locais/CI; não pressupõe que migration tenha sido aplicada, configuração esteja ativa ou destino/remote Rclone estejam provisionados. Conforme atualização do coordenador em 28/11/2026, o consentimento Google dedicado `drive.file` foi concluído e o token está em configuração privada; `about.get` sob a mesma concessão retornou `permissionId` não vazio, sem registro do valor. A configuração Rclone ainda não tem `root_folder_id`; a tentativa de `rclone mkdir` foi bloqueada pela revisão automática antes da execução, sem motivo específico registrado. Nenhuma pasta/canário foi criado e o remote ainda não foi validado. Não reativa `platform_backup`, Google Picker ou a integração aposentada de Google Workspace. Não altera o domínio de jobs, catálogo, cobrança, fila ou mídia, nem cria uma fila nova; a recuperação exige suspender workers existentes até reconciliar operações. A evidência disponível limita-se a PostgreSQL sintético e Restic/Rclone sobre destino local; integração de produção, destino remoto, custódia independente da chave e recuperação operacional ainda exigem desenho e validação próprios.
