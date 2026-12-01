# Reconciliação dos modelos de writers — 01/12/2026

## Escopo e resultado

Continuação somente leitura de writer-runtime-inventory-20261201.md, sobre main `64f58dd6d1f4644c6d44d6932a8b08ad22707f68`. Conclui o diagnóstico 8.1–8.3, sem concluir 6.4/3.3a, adotar modelos privados, instalar operadores ou autorizar publicação. As quatro identidades de container/imagem do inventário foram reconfirmadas; todos saudáveis na coleta inicial. Config/HostConfig/Mounts e fontes permaneceram iguais durante cada prova.

A PR #469 integrou os hotfixes no código; a fila de publicação atual está em release-reconciliation-queue.md. Isso não mudou o runtime inventariado.

## Canal e tratamento de dados

O nome clearbudget-vnic é hostname do servidor, sem alias SSH local correspondente. O domínio público autorizado foi resolvido, a chave do host já conhecida foi exigida (StrictHostKeyChecking=yes) e a conexão retornou exatamente clearbudget-vnic. A identidade SSH existente foi consumida pelo cliente sem ler/exibir seu conteúdo. Não foi alterado known_hosts, DNS ou configuração SSH.

Código Python transitório foi enviado em bytes UTF-8 via stdin e executado em memória com sudo não interativo. Docker consultado pelo socket Unix local explícito. Somente inspect, image inspect e compose config; sem escrita de arquivos no host, criação/parada de containers, deploy, migrations, filas ou leituras de dados de clientes. Saídas internas e stderr permaneceram capturados, sem retorno bruto ao cliente.

As funções versionadas `_validate_snapshot_source` e `prove_writer_model` foram reutilizadas em memória, incluindo identificação exata de papel/container/imagem/projeto e a comparação semântica completa. Fontes foram lidas somente depois de validar raiz/caminho, symlinks, regularidade, hardlinks, tamanho e permissões conforme o contrato existente. Valores Env e labels permaneceram no host; saíram somente nomes de chaves, códigos, metadados e fingerprints de objetos completos. Não foram emitidos hashes individuais de segredos.

## Fontes declaradas reconfirmadas

| Writer | Fonte protegida | SHA-256 |
| --- | --- | --- |
| preview-adjustment-worker | `/var/lib/markina-gallery/deploy-state/retire-prepare-20261026-09d5dfd4/active-c19441897617-2afcd06aece6.compose.json` | `7ad071c32bc32f70778273ff886255b585c8129620d742b79d96b1262f8a9ae9` |
| face-search-worker | `/var/lib/markina-gallery/deploy-state/facial-runtime-restoration/facial-restore-facial-restore-8ca145d2-20261103/face-search-worker-enabled-notifications-v1.compose.json` | `bed5ba7541f40ab2315cd801d2301b3735bc44bc8637c21923eb1454ea27d561` |
| face-index-worker | `/var/lib/markina-gallery/deploy-state/facial-runtime-restoration/facial-restore-facial-restore-8ca145d2-20261103/face-index-worker-enabled.compose.json` | `7d318d82628941d96356a574de68e477cc27a5d16aca3963b967e393e1b47863` |
| face-maintenance-worker | `/var/lib/markina-gallery/deploy-state/facial-runtime-restoration/facial-restore-facial-restore-8ca145d2-20261103/face-maintenance-worker-enabled.compose.json` | `1bb4b46257bdcd3385880acd5da3f3088b3eb185283dcb8ff359f0187cf03a7e` |

Todos pertencem ao projeto markina-gallery. Ajuste usa working_dir do próprio diretório de deploy-state; facial usa `/opt/markina-gallery/docker`. Não resolver todos a partir do Compose geral nem de uma única origem por inferência.

A primeira tentativa aplicou uma restrição ad hoc de proprietário root e classificou a fonte de ajuste como source_file_unsafe. A restrição era mais estreita que a validação existente: o arquivo tem uid1001, modo0600 e é aceito pelo contrato que admite o proprietário do checkout e valida toda a árvore privada. A prova foi refeita com o validador existente; o diagnóstico inicial não comprova arquivo inseguro. Nenhuma permissão foi modificada.

## Diferenças comprovadas

Em `2026-12-01T19:45:12.078870+00:00`, comparação dos defaults da imagem mais environment do modelo com o Env efetivo:

| Writer | Chaves adicionais no runtime | Chave de valor divergente | Chaves faltantes no runtime |
| --- | --- | --- | --- |
| ajuste | ADMIN_TOTP_LEGACY_DUAL_WRITE | APP_VERSION | nenhuma |
| cada um dos três faciais | ADMIN_TOTP_ACTIVE_KEY_ID, ADMIN_TOTP_KEYS, ADMIN_TOTP_LEGACY_DUAL_WRITE, ADMIN_TOTP_SECRET_ENV | APP_VERSION | nenhuma |

Não se divulgou nenhum valor. Isso demonstra deriva dos modelos declarados; não demonstra defeito da configuração efetiva nem autoriza restaurar valores antigos.

Uma hipótese estritamente em memória preservou essas chaves efetivas em cópia do modelo, sem salvar/aplicar ou marcar o modelo original como verified. O comparador então recusou labels: nos quatro serviços o runtime inclui `io.pickyourpic.release` e `io.pickyourpic.stage`, ausentes no modelo/defaults. Não houve labels removidos ou de valor divergente entre as chaves comuns. Uma segunda hipótese em memória preservou também esses dois labels; ainda houve recusas estruturais, em `2026-12-01T19:47:13.706893+00:00`:

- Ajuste: semantic_mismatch_cgroup. O runtime usa cgroup host; o modelo omite a opção e o contrato espera private. Hostname também não corresponde ao prefixo do ID atual e não é explícito no modelo.
- Três faciais: semantic_mismatch_hostname_default. O modelo não define hostname; o efetivo não é o prefixo do ID atual. Cgroup efetivo/modelo é private.

Não se copiou automaticamente cgroup/hostname para obter sucesso nem se ignoraram diferenças. A prova parou nesses limites; não afirmar que não existem divergências posteriores na ordem de validação. Os quatro modelos originais continuam unverified.

## Integridade e limites

Fingerprints SHA-256 conjuntos de Config/HostConfig/Mounts, iguais antes/depois das provas:

- Ajuste: `87d09d3be31b9a519fc624d09dacb5df88c993ded9023ac5c24ceda4e33f2dc9`.
- Search: `830c8fc372daf8bacee1d7124c0b57963c2c6a36414252c8eb619b0ce49e1893`.
- Index: `6020cfdc6f07e084693ced8046cf05557c93f1df49a37cbb718849fa0d8adf30`.
- Maintenance: `f26edb886546b404d0c6089f210f3a4b9f8a1d6ec1d23e19a089a5d80c33ba0f`.

A última coleta estrutural ocorreu em torno de 19:48 UTC; fonte do diagnóstico transitório SHA-256 `d94925e5d81b85aa881aac5b8932f5b67a21f95699f7d522650e1561f73a2c9e`. A fonte usa os blobs da branch, os IDs/imagens do inventário anterior e as fontes exatas da tabela. Não houve persistência de snapshots privados no PC ou Git. Os dados sanitizados desta página bastam para retomar a investigação; valores sensíveis devem ser comparados novamente apenas no host.

## Próximo gate B1

6.4 continua bloqueada: faltam modelos protegidos efetivamente reproduzíveis/revisados, contrato de drenagem/sessões, compatibilidade dos consumidores com o schema expandido e backup recuperável/custódia. Não transformar as diferenças em warnings ou usar Compose genérico. A preparação de adoção de modelos deve seguir o padrão protegido existente, preservar configurações efetivas de segurança e identidades, revalidar o estado/fingerprint e manter autorização operacional explícita antes de escrever modelos privados ou recriar serviços. Não alterar `.env`, TOTP, hostname ou cgroup durante o diagnóstico. Uma aprovação de merge não concede essa autorização.

As tasks 8.1–8.3 encerram coleta/diagnóstico e classificação, não a reconciliação operacional. Não há neste recorte outro passo mutável autorizado. Sync/arquivo das changes originais continua sujeito à revisão humana.
