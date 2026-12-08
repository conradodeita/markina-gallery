## Context

O publicador B1 associava os papéis `worker` e `preview-adjustment-worker` ao mesmo alvo `backup-worker`. Os dois processos ainda usam a imagem genérica preservada pelas publicações seguintes. O ajuste lê a prévia administrativa e falha ao tentar iniciar `rawtherapee-cli`. Com o ajuste habilitado para a pasta, a limpeza normal aguarda esse derivado antes de liberar a fonte temporária.

## Decisions

- Construir o worker a partir do Dockerfile especializado e da aplicação já aprovada. Exigir ARM64, imagem vinculada ao SHA, versão 5.13 do RawTherapee e processamento sintético sob o limite operacional. A CI nativa ARM64 já aprovou essa revisão, mas não reteve a imagem. A estação x86 não executou o extrator do AppImage ARM64 na emulação. Um job dedicado em runner ARM64 nativo gera o artefato e verifica o arquivo e o manifesto com o contrato de Docker save existente. Esse job tem apenas acesso de leitura ao repositório e não usa o ambiente de produção.
- A troca opera somente no consumidor de ajustes sob o lock de publicação comum, com inventário atualizado, aprovações e origem comprovada. Preservar mounts, rede, limites, comando e identidade de rollback. Registrar a intenção antes de encerrar graciosamente o consumidor original.
- Após verificar a troca, usar a ação auditada de reenfileirar ajustes para a pasta pelo endpoint administrativo existente. A operação reutiliza as prévias convencionais e é idempotente para resultados vigentes. A limpeza permanece a cargo do ciclo normal, com seus gates de retenção e validação.
