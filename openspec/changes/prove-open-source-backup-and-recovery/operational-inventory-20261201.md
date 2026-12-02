# Inventário operacional somente leitura — 01/12/2026

Coleta via SSH autorizado às 22h28 BRT (02/12 01h28 UTC), host clearbudget-vnic. Sem alteração de arquivos remotos, serviços, configuração ou dados. Nenhum segredo/linha de cliente coletado. Inspeções limitadas a identidades/config fingerprint, estado, portas e SELECT da revisão Alembic.

## Resultado

- API saudável: sha256:958f95f166ccc9bdfde9ecf04d07e1e36b619bbb0a8fe422181fb2fcea2090f0.
- Web saudável: sha256:4bf6701ec3bdd13a0ceb3bae73b26b48f762527d5a48fa50d250b5515296be92.
- Worker saudável: sha256:e2942aa80996d13b718892d951a14af9407b3c1c3ae41fd0277b07adfe9d6875, restart unless-stopped.
- Preview e três consumidores faciais saudáveis; IDs/imagens iguais ao inventário writer-runtime-inventory-20261201.md. DB, Redis e Nginx saudáveis. Serviços de terceiros preservados.
- API/web usam modelos de hotfix-sales-filters-20261201; worker usa hotfix-upload-parent-20261130. Não compartilham uma revisão de fonte ou modelo Compose único. Config fingerprints API/web/worker coincidem com o inventário anterior.
- Schema ativo confirmado por SELECT: 20261113_0126. Main validada fb404f891499a7689b61c1b2b26364e82c5407a8 inclui head 20261201_0133; CI 46783570600 success. Não executar código novo contra schema antigo por inferência.
- Filesystem raiz: 194 GiB totais, 71 GiB usados, 123 GiB livres (37%). Medida de capacidade, não reserva de espaço nem prova de backup recuperável.
- Recibos históricos de upload e financeiro continuam presentes. Presença de arquivo e imagem observada não equivalem à validação integral do conteúdo/rollback de cada recibo.

## Próxima tarefa acionável

Preparar a reconciliação do pacote B1 para o SHA final: revisar allowlist/blobs e cadeia 0127–0133, preservando cada modelo efetivo e os hotfixes; fechar o inventário de configuração/custódia do backup somente por metadados. O inventário atual não prova conta/raiz OAuth, chave recuperável off-host, bootstrap, drenagem ou operação de restauração real. Esses gates permanecem abertos. Conversão da carteira real e ativação de workers novos ficam após backup recuperável, plano e autorização operacional.

O alias clearbudget-vnic não resolvia localmente; acesso realizado pelo endpoint e chave existentes indicados pelo proprietário, sem editar SSH config. Snapshot sanitizado de apoio preservado fora do Git em C:/codex-data/temp/backup-runtime-inventory-20261201.jsonl. Nenhum deploy, migration, restart ou conversão executado.
