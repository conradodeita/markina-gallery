# Recuperação do ajuste em produção

## Inventário observado em 08/12/2026

- Projeto `markina-gallery`, host `clearbudget-vnic`, schema `20261207_0135` confirmado pelo recibo de publicação do upload.
- `markina-gallery-preview-adjustment-worker-1`, container `e85d15b3c6d7…`, imagem ARM64 `sha256:5c66ae1482a8a4f22bbb03e61b828bf7c9787613830e65a098b90c90b5be1dea`. O processo `app.preview_adjustment.worker` estava saudável pelo healthcheck de processo, mas a imagem era a mesma do worker geral e não continha `rawtherapee-cli`.
- O consumidor tem uma rede interna, um volume de derivados em `/var/lib/markina/derivatives` com escrita, 0,5 CPU, 768 MiB, 64 processos e reinício `unless-stopped`. Não publica porta.
- API, web, worker geral, indexador e Nginx estavam saudáveis. `https://markina.pickyourpic.com.br/api/health` respondeu HTTP 200. A porta interna publicada pelo Nginx de aplicação é `127.0.0.1:8080`. A recuperação não precisa de alteração de entrada HTTP.
- A pasta afetada estava com 64 fontes confirmadas e 64 prévias convencionais, além de 64 ajustes falhos. A quota de fontes temporárias de 64 arquivos estava cheia. A primeira tentativa além da quota recebeu HTTP 503 e a reserva foi devolvida.

## Preparação da publicação

1. Usar o SHA de aplicação publicado `3e80c336130817ea66b6d39236636ecde12c184b` e `backend/Dockerfile.preview-adjustment`. Identificar o candidato por ID de imagem e digest do artefato, validar arquitetura Linux ARM64, RawTherapee 5.13 e renderização sintética com os mesmos limites do worker. Associar a evidência ao build que realmente será importado.
2. Exigir o canal protegido `production`, autorização para o hash exato e inventário fresco do schema, modelo Compose efetivo, peers, configuração e volumes. Usar o lock de publicação compartilhado conforme `owner_wallet_release_stage.LOCK`. O perfil de upload publicado é referência para prova de paridade e autorização. Seu escopo fixo não inclui o worker de ajustes.
3. Provar que a substituição conserva o comando, os mounts, a rede, a política de segurança e o limite de recursos, e que as diferenças de configuração são restritas à imagem e aos metadados exigidos. Tratar defaults da nova imagem, inclusive `RAWTHERAPEE_APPDIR`, como parte da prova. Guardar aprovação e intenção antes de qualquer mutação.
4. Impedir reinício automático durante o encerramento gracioso do original, aguardar o SIGTERM cooperativo e saída limpa, restaurar a política para o original retido, e criar o candidato no nome operacional. Falha na drenagem bloqueia antes da criação. Não forçar a saída. Manter API, web, Nginx, workers e terceiros em execução.
5. Verificar o ID do candidato ativo, a execução da CLI, a saúde do consumidor, schema, HTTP público e invariância dos peers. Guardar original por ID e imagem para recuperação. Se houver falha após efeito, inventariar o journal e aprovar a recuperação somente do consumidor pelo mesmo lock. Preservar os dados, os derivados e os demais serviços.
6. Aguardar autorização da pasta para reprocessamento. Usar o endpoint autenticado `POST /admin/photo-folders/{folder_id}/processing/preview/enqueue`, limitado à pasta e paginado pelo cursor retornado. O endpoint preserva resultados vigentes e jobs em curso e registra auditoria. Verificar o crescimento de ajustes prontos, a redução das fontes mantidas pelo cleanup normal, o retorno de confirmações do upload e o tratamento correto das novas reservas. Evitar reenvio das fontes já confirmadas.

## Estado

Diagnóstico operacional concluído em modo somente leitura. A transferência de artefato, troca do consumidor e retomada da fila em produção exigem autorização específica e um canal de publicação compatível com este papel e schema.
