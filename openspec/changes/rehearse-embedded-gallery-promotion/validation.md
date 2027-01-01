# Evidências e fronteiras do ensaio

- 18 testes passaram no conjunto do ensaio, do inventário e do pacote, incluindo oito cenários do ensaio. Ruff e OpenSpec estrito passaram.
- A execução ARM64 [53142233844](https://github.com/conradodeita/markina-gallery/actions/runs/53142233844) preparou o pacote na main `52fb5b055ae7edb1050313488aff90d9371ccf05`, com CI verde na execução 53137451329. Passaram o build das imagens, a verificação do Nginx e a geração offline do SQL. Artefato privado `embedded-gallery-release` com digest GitHub `sha256:ecbf0c016d412603295b9532774f4b3cbb3835fb5cae89c2a00a298c6f6ce4ca`. Esse digest identifica o artefato externo e não substitui o fingerprint do manifesto interno.
- O inventário protegido 53140278138 confirmou schema 0138 e os alvos de roteamento observados. Revalidar o fingerprint do inventário antes de uma operação remota.
- O pacote baixado foi conferido pelo verificador local. Todos os seis payloads corresponderam aos hashes do manifesto. O fingerprint do manifesto é `818683f403c625c39ee7633e1f0d17f2838b3b20cccab39490e865a80ebce75b`.
- Leitura offline dos manifestos Docker confirmou tags, labels do SHA e arquitetura ARM64 nas quatro imagens. IDs de configuração verificados em `identidade-pacote-53142233844.json` na pasta local de evidências. As imagens não foram carregadas.
- A [aprovação protegida 53144375642](https://github.com/conradodeita/markina-gallery/actions/runs/53144375642) concluiu com sucesso. O recibo baixado `embedded-gallery-approval` está em estado `package_approved` e conferiu com a main `52fb5b05`, a preparação 53142233844 e os fingerprints do manifesto e do inventário 53140278138. Validade do artefato até 2027-01-08T13:23:02Z, condicionada à revisão da atualidade do inventário e do SHA antes de qualquer uso.

## Bloqueios para promoção

- O ensaio tem contrato injetado para simular o host. Falta o adaptador protegido real com lock, journal, provas de drenagem de todos os escritores e recuperação em caso de interrupção.
- Para provar a reversão após 0139, é preciso obter por canal protegido as imagens anteriores pelos IDs exatos do inventário, confirmar que podem ser usadas fora do host e subir somente em PostgreSQL sintético expandido. Verificar healthchecks, login direto, worker e troca e restauração do alias sem publicar portas. O ensaio usa uma evidência sintética de compatibilidade. Ainda não existe evidência real para liberar a reversão.
- A inspeção do Docker local confirmou que nenhuma das imagens ativas identificadas no inventário está disponível localmente por seu ID exato.
- O recibo de pacote não autoriza operações no host. Deploy, migração na produção e ativação continuam etapas separadas.

## Vínculo das entradas do operador

O verificador offline conferiu o recibo protegido, o inventário e os seis payloads reais já baixados. O relatório local `entradas-promocao-verificadas.json` fixa o SHA, fingerprints, revisões e os quatro IDs anteriores. No conjunto revisado, 22 testes passaram, incluindo a recusa de inventário modificado, recibo de outro SHA e substituição da imagem do worker no ensaio de reversão. Ruff e OpenSpec estrito passaram.

O exportador existente aceita somente API e web pelo mecanismo anterior de recuperação. Ele não comprova os serviços por alias do piloto nem permite obter worker e proxy. Para prosseguir, é necessário aprovar a obtenção das imagens exatas por um fluxo delimitado que não exporte configuração de containers, volumes, banco ou credenciais. O ensaio deve ocorrer em runner descartável e produzir somente evidência sanitizada. Até a obtenção autorizada e o ensaio bem-sucedido, a reversão para imagens anteriores permanece bloqueada.

## Exportador em revisão local

O módulo `embedded_gallery_reference_export.py` revalida o inventário antes e depois da transferência e restringe a seleção a API, web, worker ou proxy interno pelo ID exato e plataforma ARM64. A saída planejada é somente o arquivo de imagem comprimido. Passaram 27 testes no conjunto, incluindo as cinco fixtures do exportador para seleção, recusa, streaming, falha e deriva. Ruff e OpenSpec estrito passaram.

O módulo não expõe entrada remota ou workflow. Para integrá-lo, revisar a proveniência e a possibilidade de segredos nas imagens exatas, autorizar a transferência pelo ambiente protegido, limitar duração e acesso ao runner e só aceitar o arquivo após saída bem-sucedida e nova conferência de identidade. Manter as imagens apenas no runner descartável e publicar somente comprovantes sanitizados do ensaio. A integração, a transferência e o teste de reversão continuam pendentes. Nenhum acesso ao host ocorreu nesta etapa.

## Smoke preliminar das imagens anteriores

Foi preparado o script local de smoke `embedded_gallery_reversal_smoke.py`. Em runner GitHub hospedado ARM64, ele exige as imagens exatas já carregadas, cria rede interna e PostgreSQL descartável, materializa uma base sintética pelo ORM da API anterior, aplica 0139 com a imagem migrate aprovada e exercita consultas antigas às tabelas alteradas. Os binários web e Nginx são verificados sem abrir portas. A base sintética não é um dump nem uma reprodução integral do DDL de produção.

As quatro fixtures do smoke passaram, junto a 19 testes dos módulos associados. Ruff, OpenSpec estrito e git diff --check passaram. As fixtures não invocaram Docker real. A obtenção das imagens exatas e a execução no runner continuam pendentes. O smoke não substitui a prova de saúde, login direto, processamento do worker e troca e restauração do proxy.

As provas e execuções históricas de preparação e publicação examinadas não fornecem como artefato as quatro imagens exatas do runtime observado. Para evitar transferir imagens como artefatos recuperáveis, o desenho do canal protegido deve consumir o stream criptografado diretamente no runner ARM64 descartável, executar o smoke na rede interna e publicar somente metadados de resultado. Antes da primeira transferência, revisar os IDs e a proveniência das camadas para ausência de segredos e aprovar a operação específica. Não promover o pacote a partir desse smoke preliminar.

## Proveniência dos artefatos

Na main `52fb5b05`, a verificação pela API confirmou os workflows manuais de preparação, inventário e aprovação e os três artefatos vigentes. Os IDs e digests foram registrados em `entradas-promocao-verificadas.json`. Os 35 testes locais do conjunto revisado passaram, incluindo política do CI e recusa de branch ou artefato expirado. Qualquer mudança de SHA na main exige renovar a evidência antes de usá-la em um fluxo protegido.

## Recebimento da imagem de referência

O modo `--receive-role` do ensaio obtém o ID do papel no relatório de entradas verificadas. O workflow futuro deve instalar a configuração SSH revisada e fornecer o comando restrito ao coletor, ao fingerprint e ao ID aprovados. O runner recusa uma imagem com esse ID já presente, aguarda o retorno bem-sucedido do transporte, carrega em Docker e confere ID e plataforma. O destino intermediário é um arquivo temporário privado que é removido em caso de sucesso ou falha. O recibo de recebimento informa papel, ID e fingerprint. Ele não comprova compatibilidade.

O inventário sanitizado fornece IDs ativos e topologia, sem atestação de build ou conteúdo das camadas. Para a revisão antes da transferência, correlacionar cada ID com evidência de origem e registrar o resultado da inspeção do config e de todas as camadas, incluindo arquivos que tenham sido removidos em camadas posteriores. Se a revisão exigir acesso ao host, executar apenas por caminho protegido autorizado e retornar somente o resultado sanitizado por ID. A classificação de segredos do repositório pelo CI não substitui a inspeção das imagens.

O caminho de inventário aprovado em 53174973634 transporta somente metadados sanitizados. O canal legado permite somente API e web e usa a seleção do release anterior. A configuração de um comando restrito que cubra os quatro papéis, a revisão de procedência e camadas e a execução protegida permanecem pendentes na tarefa 1.5.

A validação local passou em 38 testes, incluindo recusa de saída parcial após falha do transporte, identidade já presente, imagem divergente e descarte do arquivo. Ruff, OpenSpec estrito e a política de release protegida passaram. O teste usou transferência e Docker simulados e não acessou produção.

## Comando forçado para revisão

O comando forçado foi preparado no repositório. Ele lê uma autorização que o operador deve instalar em `/etc/markina-embedded-gallery-reference-export.json`. A política inclui `run`, `sha`, `inventory_fingerprint`, `expires_at` em UTC e `images` com os quatro IDs revisados. A solicitação SSH usa `MARKINA_EMBEDDED_REFERENCE_EXPORT <run> <sha> <fingerprint> <papel> <id>`. O wrapper recusa argumentos adicionais, TTY e solicitações fora da política. A execução limita a duração e envia erros genéricos pelo stderr. Reiniciar o comando não estende a validade da autorização.

Para uma instalação autorizada, o launcher e os módulos aprovados devem ser gerenciados por root em caminho separado do checkout. Associar o launcher a uma chave exclusiva com comando forçado e sem encaminhamento, TTY ou configuração de ambiente pelo cliente. O workflow futuro deve verificar o SHA atual, o CI, a procedência dos recibos, a identidade SSH e a aprovação específica do run antes de conectar. A identidade da conta e seu acesso aos comandos de inspeção do Docker devem ser confirmados na revisão do host. Remover a autorização e a associação temporária após o ensaio.

A implementação permanece local ao PR. A identificação da conta, a revisão das camadas e procedência nos quatro IDs, a instalação da entrada restrita, a configuração das credenciais e a autorização da transferência real ainda não têm evidência. A tarefa 1.5 continua aberta.

O workflow manual preparado para revisão é `embedded-gallery-reference-rehearsal.yml`. Ele exige a main, o ambiente production, o mesmo grupo de exclusão das publicações, CI e recibos vigentes. A chave `PRODUCTION_EMBEDDED_REFERENCE_SSH_PRIVATE_KEY` e a variável `PRODUCTION_EMBEDDED_REFERENCE_SSH_USER` ficam reservadas ao comando forçado deste ensaio. A borda e as credenciais dos fluxos anteriores não são alteradas. O workflow só publica o resultado sanitizado do smoke e ainda não foi disparado.

A preparação foi validada com 66 testes locais, Ruff, OpenSpec estrito, política do release protegido, leitura do YAML e validação de sintaxe do wrapper e dos quatro passos Bash. O CI verde em 53177554176 confirma o commit anterior do PR #604. A revisão deste novo workflow e os testes com autorização e runtime reais continuam pendentes. Como o workflow exige o SHA atual da main, uma integração futura exige renovar preparação, inventário e aprovação do pacote para o novo SHA.
