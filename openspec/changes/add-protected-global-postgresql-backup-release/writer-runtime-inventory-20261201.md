# Inventário de escritores e plano B1 — 01/12/2026

## Coleta somente leitura

Coleta direta SSH autorizada pelo pedido de continuidade do inventário: host clearbudget-vnic, 2026-12-01T16:25:40.868956+00:00. Schema ativo 20261113_0126. Fingerprint do snapshot sanitizado: `be4b9f1e5aa3c3cc416074ce64175263151c5611fcfc790b35bc7735d5dad72b`. São13 serviços Markina ativos e6 containers de outros projetos; nenhum serviço foi parado, recriado ou configurado. Nenhum segredo ou linha de cliente foi emitido.

O snapshot usa docker inspect/image inspect apenas para identidades, labels, health, restart e fingerprints de Config/HostConfig/Mounts. Valores Env não são registrados. Os fingerprints não substituem prova semântica do modelo efetivo nem afirmam que ele pode ser reconstituído. Não houve lock de quiescência; é observação do instante. A consulta inicial de Alembic pelo container DB falhou sem mutação e sem imprimir stderr/configuração; a versão foi obtida por SELECT version_num FROM alembic_version com a engine da API, sem DDL nem dados de negócio.

## Serviços observados

| Serviço | Container ID | Image ID | Health | Restart |
| --- | --- | --- | --- | --- |
| api | `6b65f991c138100b86c4faba021b512726b273999faee6c765647c80f073c7ac` | `sha256:958f95f166ccc9bdfde9ecf04d07e1e36b619bbb0a8fe422181fb2fcea2090f0` | healthy | no |
| db | `56caed105a127911b597c0cdb00dc9432650dbd05d1e86d4e2920412bfb3dfe3` | `sha256:ff80089083d7365046af7f03d949a2defa14e0b09e14bd5b8f08a242291be8b2` | healthy | no |
| evolution-api | `c0db1647bc235fc412cfa9618eba14b30317b5d20b31997a2b3057130a912fe5` | `sha256:5cf854f2eb3af149ed87841c2c882d8eecff68d278aa87e765e88f7541a36409` | healthy | unless-stopped |
| evolution-db | `de2ca0cf5a16e79b6a20963c97b51fc83e713f12bad9ba399c742b20f2691570` | `sha256:ed8478222652ed5ec9cd22a74417af86b61d7cf03bea9bb4d3193be315c16567` | healthy | unless-stopped |
| evolution-redis | `3112575298ff7ee88a7e878d43feca6a26e0e861996fa0d5ce6030ca89060194` | `sha256:9a56851f1a97e0586f85f8d7f7652e65cb589b2409d965c5d6e275dfc2551907` | healthy | unless-stopped |
| face-index-worker | `21b815eb4c7403c21ed861ce583703bd4f21776fb871ae2fecd2460ce3e9bbcf` | `sha256:53acd670e8ca9636fd54c16bbd967103b66a7c1ce40e2b409b014cfefc0b2947` | healthy | unless-stopped |
| face-maintenance-worker | `b04c57313a63c89042560d464a5070038a8eb716bf288da9b83c1c144d008e84` | `sha256:ed8e1b063411bcdfd3634332860a72e9a229d43b52be1ec68a0d407bb50af46a` | healthy | unless-stopped |
| face-search-worker | `bda8017ec6d2014e3eeb98766f6fddb3fb3906b46f1c5a50b30ebc6ef2222173` | `sha256:f81cf4a7606d12a3e23318cb9998999ddc3e14557d3c0a6fbfc66fcb6c1d6692` | healthy | unless-stopped |
| nginx | `6056df0d352f848b194d717d64be98263173d56973503198da47115267190170` | `sha256:96868d9fa38f469a86d2f25787e43ee9ad330339d30be260aa9f5a338bb03751` | healthy | no |
| preview-adjustment-worker | `bdd6343eebee1e98ff2c24f368d68146c066996cd856b5eae0b229fcebdde69a` | `sha256:4543cd64f29b037fe1cae2a9c7ab546030aba3d19742e8d0a494f6b34eae30f8` | healthy | unless-stopped |
| redis | `ebfa19d492e5e4511893fac2378df26c782e1c81be938327423a041eb793e9c1` | `sha256:9a56851f1a97e0586f85f8d7f7652e65cb589b2409d965c5d6e275dfc2551907` | healthy | no |
| web | `9df08dd6933adfe8af24f362745162ecade8e5a5d9d03cbe62a5bf718a44a16e` | `sha256:4bf6701ec3bdd13a0ceb3bae73b26b48f762527d5a48fa50d250b5515296be92` | healthy | no |
| worker | `34f48001dd47a39edec94fb8b43e3cce8de1bc930293933d5940ac99af2e6713` | `sha256:e2942aa80996d13b718892d951a14af9407b3c1c3ae41fd0277b07adfe9d6875` | healthy | unless-stopped |

## Configuração declarada e fingerprints

API/web pertencem ao projeto Compose específico do hotfix financeiro; worker e consumidores mantêm outros modelos. Não inferir uniformidade pela marca Markina ou por labels OCI históricos. Flags GLOBAL_POSTGRESQL_BACKUP_ENABLED e GLOBAL_POSTGRESQL_SELECTIVE_RESTORE_DISPATCH_ENABLED estavam ausentes nas inspeções iniciais dos serviços Markina; não foram criadas/alteradas. Ausência é o estado observado, não prova de configuração futura.

### api

- Projeto: `markina-gallery-app-54decb99848c77d4f55ccf3908da45a8`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/hotfix-sales-filters-20261201/candidate-api.compose.json`.
- Config SHA256: `d61b57a25351974669634f089ed6f9b9a5b3d2a6d260e44fdcef545cccfc038b`.
- HostConfig SHA256: `92267418904f9ed41d23f7be2e46342ca6606f1e44f1b5719dea4196c3c3b9e1`.
- Mounts SHA256: `9ee5664d36b2ce5680315be306ae99c60005142e4cb88b676b2a76026e0b6edd`.

### db

- Projeto: `markina-gallery`.
- Fonte declarada: `/opt/markina-gallery/docker/docker-compose.yml`.
- Config SHA256: `e09b981707447d65b58a993b13fd4452f9a11abbc83c267321e3813adb4b4a2f`.
- HostConfig SHA256: `e876eeaf6a808b552bd8082f53ff65b6254cb8c32c981fbd4ac3c6030b72baa0`.
- Mounts SHA256: `9f4c41aac6492d6534e163fe13c8eae5b44ed29aaf7710dce3f225876bb9a811`.

### evolution-api

- Projeto: `markina-gallery`.
- Fonte declarada: `/opt/markina-gallery/docker/docker-compose.yml`.
- Config SHA256: `6b94695f5e69ce84c359a4b79927b256142f2d5dbff380aecbdf73f62f1858b5`.
- HostConfig SHA256: `e8d69ff08e37193e8a6c0cb7dd03cc4b905da3763db3b96a5af0a2eec2f77198`.
- Mounts SHA256: `279e9a74cbb58c426e6a3e67fd05d098509d5b8bd56c39e07d75ea2f45dfdf7a`.

### evolution-db

- Projeto: `markina-gallery`.
- Fonte declarada: `/opt/markina-gallery/docker/docker-compose.yml`.
- Config SHA256: `c1439bb4f081f001b4e17b5229327bf154995126090827ccb22f199634d9e65d`.
- HostConfig SHA256: `ac0c0628e8bee778e7816c5622cd2d09ebf502ca69d2b12067ed94b0956ecdec`.
- Mounts SHA256: `8b50849456ff62b39ed2827cd280ae12bcf4b36cb123416ea256114019b65853`.

### evolution-redis

- Projeto: `markina-gallery`.
- Fonte declarada: `/opt/markina-gallery/docker/docker-compose.yml`.
- Config SHA256: `966950126b7b189ba84c5b43b2f9e027cd2168f65f786a25c92d7f0473659c4d`.
- HostConfig SHA256: `354c9b054eebc4cbcaac53bb1ce1eed71129c1e9ff1c288d96727e2bb0329aca`.
- Mounts SHA256: `aa7bf91c6717d20c14bb36fd57c4db6fbad221c1b1a081606766b65c22e5722a`.

### face-index-worker

- Projeto: `markina-gallery`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/facial-runtime-restoration/facial-restore-facial-restore-8ca145d2-20261103/face-index-worker-enabled.compose.json`.
- Config SHA256: `639c5ab589ad7d4665dd90a635b7aa34dc6d50cce9a43cc14d528c36264383d1`.
- HostConfig SHA256: `6214c8c1e388a4abe1457a3579d598ba52de289b193d683ab5077debc0957a85`.
- Mounts SHA256: `8715d59d8712083276e044a8fc331c4e901ba8779eeed6d304a49329d076d946`.

### face-maintenance-worker

- Projeto: `markina-gallery`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/facial-runtime-restoration/facial-restore-facial-restore-8ca145d2-20261103/face-maintenance-worker-enabled.compose.json`.
- Config SHA256: `2e9747d93051b583240215cd3be5ddadd96c3806db6f7a93184b20f0300af42b`.
- HostConfig SHA256: `39b49605bb4f0d61d5a292d2a762b69ca21d548e74afde12cd67689a44fdfdc0`.
- Mounts SHA256: `51279e92bba9c86f4caeb21f4bd64c7a1b7e2b12ac0274b06d778630e2833877`.

### face-search-worker

- Projeto: `markina-gallery`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/facial-runtime-restoration/facial-restore-facial-restore-8ca145d2-20261103/face-search-worker-enabled-notifications-v1.compose.json`.
- Config SHA256: `2adc459baf40537ee41149909b5a56637d42efefcf24dd3c1131430cd4d34297`.
- HostConfig SHA256: `c6597579d3d7ceb1e6281e39d502b7726daf7c22cfed753def9753c1965e4a13`.
- Mounts SHA256: `62235cc157fc2fb67c474bf972662f95626bd9576c2b1e1848fc5e4237cb54a5`.

### nginx

- Projeto: `markina-gallery`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/nginx-provenance/c0ce1e618fc50e074743f7c628d5e9688def3616727523e482d40e4156e9e777/candidate.compose.json`.
- Config SHA256: `e74e4ddb55b810ea04a3af4e1429e9b73a59a63e9a6beacd999cddc44837cb17`.
- HostConfig SHA256: `7d2ef0a9edabe568487fe0ce85a864e8aff204a0f20a19642123ceb310eea12f`.
- Mounts SHA256: `be99cc54f02623fd18d0ca1a26cb4b8ef842f74a2315e9156d704c9764dc5529`.

### preview-adjustment-worker

- Projeto: `markina-gallery`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/retire-prepare-20261026-09d5dfd4/active-c19441897617-2afcd06aece6.compose.json`.
- Config SHA256: `c566ca28be267dce63d7da6482f100ecd69fd70abe5eccca3c574a445f4c3684`.
- HostConfig SHA256: `7ea65815e9d25f3ce01903bc90b1cc4b1a501532ee7bf17f37316935e11fe2e0`.
- Mounts SHA256: `8c485c5811d613049a4c990a88c54f9e70c029339663977f9fbe16f24ead4276`.

### redis

- Projeto: `markina-gallery`.
- Fonte declarada: `/opt/markina-gallery/docker/docker-compose.yml`.
- Config SHA256: `a321e74f6a5bbf25a17f399d07da041a7b38551c20fec0810cc32f3de2c0b838`.
- HostConfig SHA256: `5a3f2907581e1b66379470418c73bbffd14a75a26104fe644e76f6c928f89028`.
- Mounts SHA256: `43eb56d9c8b620246884245394fa7b04db8b5ac373d0ff1b4ae711dcbc5576b2`.

### web

- Projeto: `markina-gallery-app-54decb99848c77d4f55ccf3908da45a8`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/hotfix-sales-filters-20261201/candidate-web.compose.json`.
- Config SHA256: `56224a5b047a27c1730bceb712cb831eafbe0b9c14883176158d606e1e357829`.
- HostConfig SHA256: `b56c9b63c83fda1ea97b8704a0d743d05142d08f7f78ea7b4ef084b818470ba7`.
- Mounts SHA256: `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`.

### worker

- Projeto: `markina-gallery`.
- Fonte declarada: `/var/lib/markina-gallery/deploy-state/hotfix-upload-parent-20261130/candidate-worker.compose.json`.
- Config SHA256: `05359e7d99c6a33510843dd9a8a3f65af381dc12915935478a5384a22522ed6b`.
- HostConfig SHA256: `5edd5b13aa6bb8dbc97e3c066624618ac94275eb124ed324ad500f60db38b72a`.
- Mounts SHA256: `09c000442650da97235086b265eda7833801559ba1cd2258ff9b99c08572858f`.

## Plano de fronteiras a revisar antes do adapter mutável

1. Revalidar as identidades observadas e os modelos efetivos sob o lock comum; recusar identidades extras, ambiguidades ou deriva. Não importar Config/Env como payload do GitHub nem substituir fontes protegidas por Compose genérico.
2. Conferir backup recuperável do estado corrente, capacidade e autorização específica do SHA/run/serviços antes de qualquer parada. Inventário de capacidade e artifact B1 não equivalem a essa prova.
3. Drenar entrada da API e jobs; o conjunto mínimo de writers a conferir é api, worker, preview-adjustment-worker, face-search-worker, face-index-worker e face-maintenance-worker. A parada deve usar IDs/modelos comprovados e término gracioso, sem forçar kill ou presumir fila vazia. Confirmar ausência de processos/sessões escritores e preservar jobs/leases duráveis para reconciliação. Tempos/limiares de drenagem e canal de manutenção ainda exigem definição sustentada no runtime.
4. Web é componente de entrada/apresentação e publicação, sem ser presumida writer direta do banco. Definir a manutenção sem mudar Nginx/DNS/certificados por inferência. Não parar db, redis, nginx, evolution-api, evolution-db, evolution-redis ou os6 containers de terceiros como parte da quiescência dos writers.
5. Só após quiescência comprovada: aplicar cadeia0126→0132 com imagem migrate do mesmo SHA e confirmar revisões. Em falha preservar schema/dados e writers parados; não executar downgrade, restore automático ou reativar bins incompatíveis.
6. Publicar somente api/web/worker do bundle, mantendo configuração efetiva e flags de backup inativas. Os consumidores facial/ajuste também escrevem no schema e exigem prova de compatibilidade com0132 antes de serem retomados; o bundle atual não os atualiza. Não inventar equivalência de SHA entre suas imagens especializadas e o bundle.
7. Conferir health/configuração/mounts/portas dos serviços selecionados e identidade dos serviços protegidos/terceiros. Só retomar consumidores compatíveis mediante plano revisado; manter efeitos externos suspensos em restauração até reconciliação de filas. Rollback de código conserva schema expandido e requer compatibilidade, sem inferir que imagens anteriores são compatíveis.

## Gates concretos ainda abertos

- Falta comprovar semântica dos modelos declarados contra configuração efetiva, não apenas fingerprints. Não se leu/persistiu Env ou conteúdo de arquivos privados para encerrar isso por suposição.
- Falta contrato de drenagem/sessões e mecanismo de manutenção/revisão do plano de parada dos seis writers. O capacity-inventory não oferece essas provas.
- Falta prova de backup recuperável/custódia/configuração e compatibilidade dos consumidores preservados com o schema expandido.
- Os hotfixes upload/filtros financeiros continuam adiados. Os digests observados coincidem com os repasses e devem ser preservados como comportamento antes de substituir api/web/worker, sem implementar esses fixes nesta etapa.
- Esta leitura direta não é recibo do workflow protegido nem fingerprint de aprovação de mutação. Não fechar tasks3.3a/3.4/6.4 nem habilitar executor operacional com este documento.

## Resultado deste job

Canal de leitura localizado; snapshot sanitizado coletado; mapa de writers/protegidos e plano de fronteiras reconciliados. Não houve testes de carga nem repetição de suítes, commit/push, deploy, migration ou alteração de produção nesta coleta. Próxima decisão revisável: aprovar o contrato de drenagem/compatibilidade a ser implementado, com os gates acima explícitos.

## Prova semântica somente leitura — 2026-12-01T16:35:07.764328+00:00

Código local revisado/testado executado transitoriamente em memória via stdin SSH, sem instalar arquivos no host. Fonte da prova SHA256 `5c4d23125bf7fe26b888a5c4c496d8e7b8480e55f358b928f629a3d4011256a4`. São conferidos snapshot JSON regular sem symlink/hardlink, tamanho máximo2MiB e raiz permitida; configuração resolvida por docker compose config em memória, perfis facial/preview-adjustment, e imagens/inspect fixados pelos IDs coletados. Config/HostConfig/Mounts foram comparados antes/depois da prova; não foi adquirido lock de quiescência e a leitura não autoriza mutação. Nenhum Env ou conteúdo de arquivo foi impresso/persistido fora do host.

| Writer | Resultado | Evidência sanitizada |
| --- | --- | --- |
| api | verified | `c3261fad4df5f0689d831d3d0f095e944fe7f993af315486849d0d4d568decfb` |
| face-index-worker | unverified | `semantic_mismatch_environment` |
| face-maintenance-worker | unverified | `semantic_mismatch_environment` |
| face-search-worker | unverified | `semantic_mismatch_environment` |
| preview-adjustment-worker | unverified | `semantic_mismatch_environment` |
| worker | verified | `363d9d3639bb3deb69e2ab52671e3f14e6b35cb38a2dba02feaa1960f0041574` |

A primeira coleta de modelos omitiu os perfis e quatro serviços não apareceram na saída config; diagnóstico de flags/identidades confirmou essa causa sem alterar runtime. Incluídos os perfis existentes, as provas foram recusadas por semantic_mismatch_environment nos três consumidores faciais e no ajuste. Isso é diferença de configuração observada entre fonte declarada e runtime; não afirmar que há segredo inválido, configuração insegura ou que o runtime deva ser alterado. O conteúdo da divergência não foi exposto e não foi resolvido por suposição.

Duas tentativas ad hoc de leitura retornaram erro antes de gerar evidência útil; o transporte foi fixado em bytes UTF8 em vez da codificação de texto padrão do Windows. Não foram tratadas como falha do servidor nem de versão SQL. Os resultados úteis são os snapshots explicitamente datados acima.

Pré-requisito de drenagem delimitado no código candidato: preview_adjustment.worker não tratava SIGTERM/SIGINT, diferente dos consumidores geral/facial atuais em Git. O novo handler local termina process_one, não inicia ciclo seguinte e acorda espera ociosa; não comprova que a imagem publicada tenha esse comportamento nem autoriza substituí-la.

Publicação continua bloqueada pela reconciliação explícita do ambiente dos quatro consumidores, prova de compatibilidade/schema, backup recuperável, rotina de parada/sessões e aprovação operacional. Não liberar um adapter mutável aceitando divergência como warning.
