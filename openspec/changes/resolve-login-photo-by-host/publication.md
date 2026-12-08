# Publicação da foto de login por tenant

## Autorização e escopo

Em 08/12/2026, após a informação de que o PR #524 permanecia aberto e sem publicação, o proprietário solicitou prosseguir e finalizar o trabalho. Reforçou a verificação da main e do estado real do servidor para preservar as correções existentes. O escopo é integrar e publicar a correção de resolução da foto, reutilizando o perfil protegido `api-web` de `release-api-web-on-current-0135`.

## Verificação da main

Remoto consultado em 08/12/2026: `2a34215c61dcb8c91e9c6d9613cfceefe56dbec8`. A branch dedicada `codex/fix-login-photo-host-scope`, no checkout dedicado já existente, recebeu essa main por merge sem conflitos. O diff funcional relativo à main permanece limitado a `branding_context.py`, aos endpoints de marca em `main.py` e aos testes de marca. Frontend, Docker, upload de mídia, facial e ajuste de prévias permanecem iguais à main.

## Verificação do servidor

Inventário SSH somente leitura: host `clearbudget-vnic`, aplicação em `https://markina.pickyourpic.com.br`, proxy existente em `127.0.0.1:8080`. API e web saudáveis na revisão `0a1eb1d2c6337405e6f332b2c5a0d0bed9843910`, schema `20261207_0135`.

Worker de prévias: contêiner `9a2bcc92e6f5`, imagem `sha256:0d32ad3b30eaeaa2a4e7dd4ab57fd538660d8462f856ed7c695125d39760bd2c`, saudável, zero reinícios, 500000000 NanoCPUs e 805306368 bytes. A saída da CLI confirma RawTherapee 5.13; a opção `-v` imprime ajuda e retorna 255, portanto esse exit code isolado não indica falha do worker.

O indexador facial estava saudável com 24 reinícios acumulados antes desta publicação; isso constitui baseline preexistente, sem intervenção neste escopo. API e web estavam sem reinícios. O endpoint anônimo de marca retornava `login_photo_url: null` e o ativo sem contexto retornava 404, confirmando a falha vigente.

## Plano de impacto

Usar os workflows existentes `login-photo-0135-artifact.yml` e `login-photo-0135-publication.yml`, com `profile=api-web`. Somente API e web entram na substituição; há possibilidade de breve indisponibilidade HTTP durante a troca e o reload do proxy existente. Os contêineres anteriores ficam retidos para recuperação. O perfil exige schema 0135 antes/depois e não executa backup nem migration. Não alterar configurações, portas, volumes, dados comerciais, arquivos de marca, workers, infraestrutura vizinha nem a exceção pendente do lote anterior.

O stage será vinculado ao hash do manifesto; o inventário protegido será apresentado antes do publish e seu fingerprint será usado como aprovação. Após a publicação, conferir o recibo `published_verified`, a imagem já salva no login anônimo, cache privado sem armazenamento, convites inválidos, schema e a identidade/configuração dos serviços fora da troca. A substituição de imagem será coberta com arquivos sintéticos no teste; a foto real do proprietário não será sobrescrita para validação.

## Evidências

- Revisão reconciliada com a main por `3d3fb923`: `tests/test_tenant_configuration.py` e `tests/test_tenant_hosts.py`, 32 passed em 170,14 s, PostgreSQL local sintético exclusivo. Inclui upload/substituição, isolamento entre tenants, origem ambígua, convite inválido, host reservado e ausência de cache.
- Regressão `tests/test_photographer_credits.py -k upload_camera_jpeg_with_mpf`: três passed, 52 deselected, em 37,85 s. Protege foto principal MPO, recusa de conteúdo inválido e débito único/replay. Nenhum lote real foi iniciado ou recuperado.
- Ruff direcionado, OpenSpec strict e `git diff --check` aprovados. Frontend, Docker, workflows e scripts do publicador permanecem iguais à main. Os testes Linux do publicador são ignorados no Windows por dependerem de `fcntl`; sua execução permanece coberta pelos gates Linux da CI.
- Foto real preservada antes da troca: arquivo presente, SHA-256 `35557fb830997f3ea49c758646ca32f030991755ea45a1cc6ae5e1889a892307`.

Recibos da CI e publicação serão acrescentados conforme concluídos.

## Integração e próximo gate

O proprietário informou CI verde e a consulta confirmou sucesso na execução [48144753173](https://github.com/conradodeita/markina-gallery/actions/runs/48144753173), head `8d83979e167f10532966d816b393bb0d29f64285`. A main ainda era `2a34215c`, o PR estava mergeable/CLEAN e foi integrado por merge no [PR #524](https://github.com/conradodeita/markina-gallery/pull/524), revisão `b24e76e02c85627437686b3ce0298053af61b34e`.

A [CI push/main 48150234389](https://github.com/conradodeita/markina-gallery/actions/runs/48150234389) começou para essa revisão. O build [48150270514](https://github.com/conradodeita/markina-gallery/actions/runs/48150270514) foi solicitado antes do fechamento desse gate e recusou a CI pendente na etapa de verificação, sem construir imagens nem publicar artefato. Não houve stage, inventário protegido nem publicação desta revisão. Após CI push/main verde, iniciar uma nova execução (não reexecutar o run anterior, pois o contrato exige run_attempt=1) de `login-photo-0135-artifact.yml` na main, conferir revisão exata e seguir stage/inventory/publish com `profile=api-web`.

O acompanhamento foi pausado seguindo o pedido anterior do proprietário para aguardar seu resultado quando restar somente CI. A task 2.2 permanece pendente porque ainda falta CI da main e build ARM64. Produção permanece sem alteração por este trabalho.

## Retomada com CI #1761 aprovada

O proprietário informou o resultado e a API confirmou `success` na CI #1761/run 48150234389 para `b24e76e02c85627437686b3ce0298053af61b34e`; a main ainda corresponde a essa revisão. O novo [build ARM64 48155314914](https://github.com/conradodeita/markina-gallery/actions/runs/48155314914) concluiu com sucesso. Artefato 16211749508 não expirado; manifesto lido sem baixar os arquivos de imagem para C:, fingerprint `1c575c4c91978a8153af1fcec9952e2c7b7ff3cca6b896540503070dca876e2a`. Imagens: API `sha256:427745816ee8ccd54312dfb2bad6693624a111a937c4e2830d882dd6864ef423`; web `sha256:eb2dd415e427d784d242445590bca6890cdac5242bd10d43ef99fc3d91925f74`.

Nova leitura SSH confirmou os mesmos contêineres/imagens de produção do baseline, saúde e schema 0135; worker de ajuste preservado com zero reinícios e limites originais, indexador saudável ainda com 24 reinícios acumulados.

O [stage protegido 48155783572](https://github.com/conradodeita/markina-gallery/actions/runs/48155783572), `profile=api-web`, passou no job verify e aguarda revisão humana do environment production no job prepare. Nenhuma importação ou troca foi executada nessa espera. Próximo passo: proprietário aprovar prepare no GitHub; conferir staged_verified e então solicitar inventory para a mesma revisão/build, release=none, approval=none. Não aprovar automaticamente a própria revisão humana nem contornar o gate por SSH. Tasks 2.3 e 2.4 permanecem pendentes.

## Estágio concluído e inventário protegido pendente

O stage 48155783572 concluiu com `success` e recibo `staged_verified` às 20:38:55 UTC de 08/12/2026, vinculado ao fingerprint do manifesto registrado acima. Somente as imagens foram importadas; API e web não foram substituídas.

Foi solicitada a execução [inventory 48156515168](https://github.com/conradodeita/markina-gallery/actions/runs/48156515168), `profile=api-web`, revisão `b24e76e02c85627437686b3ce0298053af61b34e`, build 48155314914, release=none e approval=none. Ao novo pedido de prosseguir, a consulta confirmou main inalterada e job verify aprovado; prepare permanece `waiting`, com deployment pendente no environment production e revisor `conradodeita`. Foi solicitado ao proprietário liberar esse gate no GitHub. Não há fingerprint de inventário disponível antes da execução de prepare, e nenhum publish foi disparado. Próximo passo: conferir inventory_verified após a aprovação, apresentar o inventário/fingerprint e disparar publish do mesmo perfil/revisão/build; a publicação também deverá passar pela revisão do environment.

## Inventário verificado e publicação solicitada

O proprietário informou verde e a consulta confirmou sucesso no inventário 48156515168. Recibo `inventory_verified` de 08/12/2026 às 20:42:47 UTC: perfil `api-web-0135-v1`, schema `20261207_0135`, 84 contêineres preserváveis e fingerprint `82b418aaba8933b21ea7f97b81107a2848b3a7ed8899fd852f73c82a0e45921d`. Originais: API `69bd480a600f`/imagem `ba067d5bf1d8`, web `a26e7f212ae5`/imagem `278a98c30dfa`. Candidatos e manifesto correspondem ao build registrado acima. A main ainda era `b24e76e0`.

Após apresentar escopo/inventário e reiterar a preservação dos 84 peers, foi solicitada a [publicação 48157032539](https://github.com/conradodeita/markina-gallery/actions/runs/48157032539) com profile=api-web, mesma revisão/build e release/approval iguais ao fingerprint do inventário. Aguardar a revisão humana do environment production e o recibo antes de marcar a task 2.3. Após sucesso, verificar HTTPS anônimo, hash da foto original, cache e convites inválidos, schema e identidade/reinícios/limites do worker de prévias; nenhum upload real para testar.

## Publicação concluída e verificação final

Em 08/12/2026 às 17:45 BRT (20:45 UTC), a publicação 48157032539 concluiu com `success` e recibo `published_verified`, revisão `b24e76e02c85627437686b3ce0298053af61b34e`, fingerprint `82b418aaba8933b21ea7f97b81107a2848b3a7ed8899fd852f73c82a0e45921d`, schema `20261207_0135`, 84 peers preservados e backup=null (perfil sem backup/migration).

API ativa `9211a23d3369583a14516add722b3a9cd1ff4f52ecf524a5304c2727b69198fb` e web ativa `97c3377098a639e5ce47b12cc0135ed9b68a72b74cc2e2081fd5f98556aacb4a` usam as imagens/revisão do build aprovado, ambas saudáveis e sem reinícios. Os originais foram preservados, parados, como `pyp-login-photo-retained-api-82b418aaba89` e `pyp-login-photo-retained-web-82b418aaba89`, com os mesmos IDs/imagens do inventário. O proxy e o banco continuam nos IDs originais.

Verificação independente somente leitura, após a publicação:

- HTTPS `/` e `/api/health`: HTTP 200; saúde da API `ok`.
- HTTPS anônimo `/api/branding`: HTTP 200, `login_photo_url=/branding/login-photo`, `Cache-Control: private, no-store`. Antes da publicação era null.
- HTTPS anônimo `/api/branding/login-photo`: HTTP 200, image/jpeg, 522953 bytes, `Cache-Control: private, no-store`. SHA-256 `35557fb830997f3ea49c758646ca32f030991755ea45a1cc6ae5e1889a892307`, idêntico ao arquivo salvo e ao baseline anterior à troca; nenhum upload, substituição ou edição da foto real foi necessário.
- Convite explicitamente inválido: metadados neutros com login_photo_url=null; imagem retorna 404. Logo sem contexto autorizado continua 404.
- Worker de prévias original `9a2bcc92e6f5ef0bcd8548d7040f4df05c52668b1dc6b7f9437f7034e01a2405`, mesma imagem dedicada `sha256:0d32ad3b30eaeaa2a4e7dd4ab57fd538660d8462f856ed7c695125d39760bd2c`, running/healthy, zero reinícios, 500000000 NanoCPUs e 805306368 bytes. A CLI confirma RawTherapee 5.13. Não foi parado nem substituído por este deploy.
- Indexador facial original `b2451302c598`, saudável com os mesmos 24 reinícios acumulados do baseline; sem intervenção neste trabalho. Schema consultado no banco permanece 0135.

O contrato de substituição da foto foi revalidado com uploads sintéticos nos testes PostgreSQL (task 2.1); a publicação comprova o caminho HTTPS anônimo até o arquivo real preservado. Não foi executado novo upload real, lote de fotos, OTP ou acompanhamento do processamento do fotógrafo. Não se afirma aceitação visual nova em navegador anônimo: a tentativa de reutilizar o navegador encontrou sessão de ferramenta expirada, sem alterar a página ou dados; o frontend permanece com o layout e a media query já validados. A nova foto aparece ao reabrir/recarregar a entrada elegível; a tela que já está aberta não recebe atualização em tempo real. Smartphone permanece sem foto conforme o layout vigente.

Implementação e publicação concluídas. Sincronização do delta e arquivamento continuam sujeitos à revisão humana, sem executá-los automaticamente neste fechamento. Nenhum ajuste de capacidade nem recuperação da exceção do lote anterior foi realizado.
