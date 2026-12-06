# Plano operacional da carteira do proprietário

## Escopo e autorização

Preparar a publicação do código e, em operação autorizada separada, converter somente a carteira própria do proprietário. O destino previsto é markina.pickyourpic.com.br com HTTPS 443 e o listener interno existente 127.0.0.1:8080. Confirmar esses vínculos em leitura na janela. O PostgreSQL continua na rede interna atual. A conversão não requer porta nova, troca de proxy, alteração de credencial ou migration de schema.

O caminho de produção será definido e revisado com o SHA integrado e o recibo de CI. A função de conversão é interna à aplicação e recebe transação do chamador. Não criar rota pública ou disparar o workflow de UI 0134 como substituto da operação específica de dados. Submeter o executor protegido que vincula aprovação, SHA, identidade do proprietário, fingerprint e recibo antes de qualquer execução de escrita.

## Inventário protegido em leitura

- Identificar a revisão em execução, o schema, as imagens, o listener e a saúde dos serviços vinculados. Confirmar backup global íntegro e recuperabilidade conforme o preflight da carteira.
- Verificar que existe um único vínculo ativo do proprietário com seu tenant. Confirmar modo ilimitado, saldo algébrico zero, nenhuma operação de upload, compra ou recuperação com risco de atravessar a troca e ausência de reservas pendentes. Registrar evidência de quiescência do próprio tenant.
- Apurar contagens agregadas do tenant próprio com a regra ensaiada. Registrar quantidade confirmada, quantidade sem confirmação, marco de corte e cobertura das fontes. Revisar a cobertura antes do GO e interromper a operação se ela for inconclusiva para o acervo que se pretende representar.
- Confirmar os contratos de autenticação forte e concessão exclusiva do proprietário. A evidência sanitizada omite IDs públicos de clientes, nomes de arquivos, conteúdo das mídias, credenciais e extratos pessoais.

## Conversão e verificação

1. Na janela aprovada, aplicar sob trava operacional e com novos uploads próprios em quiescência comprovada. Revalidar saldo, reservas, identidade, corte e cobertura dentro da transação autorizada. Abortar se houver divergência. Confirmar modo finito, saldo zero e resumo informativo único antes do commit.
2. Conferir a tela de Créditos em sessão do proprietário, HTTP, saúde e operação dos demais Tenants. Entregar ao proprietário com saldo 0,00 para a primeira concessão e upload de teste deliberados.
3. Reutilizar o procedimento de rollback de use-finite-owner-credits. Antes do commit, qualquer falha reverte a transação. Depois do commit, reconciliar o estado sem editar lançamentos existentes ou revertê-los automaticamente após novas operações financeiras.

Referência operacional da conversão em [conversion-preflight.md](../use-finite-owner-credits/conversion-preflight.md).

## Evidência da integração e do inventário sintético

O PR 512 integrou o candidato na main 41844a14eb62264f4d81ec886dc0316b40a0a905. A CI 47669147767 concluiu com sucesso e classificou a publicação como protegida. O manifesto da publicação comum ainda declara schema 20261113_0126, e o executável pós-B1 é específico da transição 0133 para 0134. O último recibo 47639941132 confirma 0134 ativo. Preparar um caminho explícito para publicar API e web mantendo o schema 0134. A conversão de dados conserva aprovação própria.

O inventário usa uma transação READ ONLY em REPEATABLE READ. O resultado contém schema, modo da carteira, evidência de saldo zero e contagens agregadas de operações e fotos. O SQL local owner-wallet-readonly-41844a14.sql tem SHA-256 d552f9512ad2d3d45565d3d8456b435165f0ed32f50358d73552b10a8ece6da5. O ensaio PostgreSQL 17.11 com dois tenants distinguiu fotos confirmadas e cadastros sem confirmação, excluiu a capa e as fotos do outro tenant e confirmou a transação somente leitura. O recibo owner-wallet-readonly-41844a14-synthetic.json é sintético e o contêiner foi removido.

O inventário real foi autorizado e executado em 06/12/2026, com a revisão d59ad966 ativa, schema 20261204_0134, dez serviços saudáveis e HTTP 200 local e público. A leitura confirmou carteira própria única no modo ilimitado, saldo algébrico zero e ausência de operações pendentes nas categorias da conversão. A cobertura agregada e o digest da consulta constam do recibo privado owner-wallet-readonly-41844a14-production.json. A leitura representa um instante do servidor e deve ser repetida para a autorização de escrita. O restore já demonstrado no run 47637724424 valida uma cópia 0133. Confirmar a identidade e a recuperabilidade de uma cópia adequada ao estado 0134 antes da conversão.

## Preparação da publicação sem mudança de schema

Origem observada d59ad96610cae503a5f6b9fc2ccca6ba903cdf71, recibo protegido 47639941132 e schema 20261204_0134. Candidato de aplicação 41844a14eb62264f4d81ec886dc0316b40a0a905, árvore ca47f30af92f52368fc19df5798342dc23fa8a4b e CI 47669147767. O delta efetivo de aplicação está em dois módulos de API e duas telas/componentes web. Migration, Dockerfiles, Compose, dependências, workers e scripts de operação têm os mesmos blobs na origem e no candidato.

O canal comum fornece mecanismos de export da imagem API base, build ARM64 e transferência por chave restrita, mas a seleção do runtime e a recuperação desse perfil checam 0126. O programa pós-B1 usa proveniência e modelos privados úteis, mas o perfil executável exige a transição 0133 para 0134. Reutilizar os mecanismos de evidência, isolamento, trava e preservação dos originais. Submeter um perfil próprio 0134 que aceite o journal publicado da origem como testemunha, restrinja seleção a API e web, preserve os outros oito serviços e recuse mudanças de schema. Manter os contratos históricos sem ajustes globais de constantes.

A CI da main construiu e verificou runtimes AMD64 e ARM64, mas não gerou um bundle de publicação. O empacotamento protegido precisa pin da imagem API base ativa e do Dockerfile web, digest do pacote e IDs das duas candidatas. Antes do GO, ensaiar sucesso, recusa por schema/digest e retorno aos originais no catálogo 0134 sintético. O retorno de binários é uma operação própria. O backup comprovadamente restaurado no ciclo anterior era 0133. Localizar uma cópia 0134 já validada ou solicitar uma cópia pontual e respectivo ensaio isolado.

## Backup pontual 0134 e proteção do ensaio

A consulta de metadados autorizada encontrou cinco snapshots, com marcador validado correspondente à cópia anterior à migration 0134. Em 06/12/2026, uma única cópia 0134 autorizada criou um novo snapshot no destino cifrado existente. O recibo privado registra a identidade aprovada e o digest do arquivo. A releitura conferiu o marcador, o digest, o tamanho e os seis snapshots após a operação. O schema permaneceu 0134, os dez serviços e respectivos horários de início foram preservados, os healthchecks retornaram HTTP 200 local e público e o container temporário foi removido. A evidência está em owner-wallet-backup-0134-41844a14-production.json e owner-wallet-backup-0134-41844a14-metadata-reverified.json.

O ensaio isolado desse ID recebeu autorização própria. O workflow anterior escolhia o último snapshot validado na execução, após a revisão humana. Para vincular a operação ao ID aprovado, o workflow passa um seletor completo opcional até o resolvedor. O resolvedor bloqueia a divergência antes de ler o dump, preservando o fluxo histórico sem seletor. A revisão production do novo run permanece necessária. O backup gravado e validado por hash ainda precisa do recibo de restore e do cleanup isolado.

## Limpeza após a entrega

Após verificar a carteira finita em produção, inventariar temporários do empacotamento, do restore isolado e dos testes desta entrega. Usar os IDs, nomes, hashes e recibos das execuções para confirmar a origem e a ausência de referências ativas antes de remover. Preservar o PostgreSQL ativo, mídias reais, backups, recibos, imagens e containers necessários para rollback e recursos de outros projetos. Registrar os itens efetivamente removidos e conferir o espaço em disco, a saúde dos serviços e HTTP após a limpeza.

## Restore 0134 verificado e empacotamento de API/web

O run 47687815746, tentativa 1, executou o restore isolado do snapshot 0134 aprovado em PostgreSQL 17.11. Os recibos validated e cleanup_verified corresponderam ao SHA de suporte integrado, ao snapshot, ao digest e tamanho autorizados e ao mesmo alvo descartável. A verificação independente confirmou a ausência do container e da pasta temporária e HTTP 200 local e público.

Para empacotar, usar apenas a árvore de aplicação 41844a14 com a API ARM64 da publicação d59ad966 como base. O bundle revisado dessa base está no run 47588965285. O build deve conferir o digest integral do bundle antes de carregar a imagem, fixar o ID-base API pelo manifesto e conferir labels, arquitetura e digest das duas imagens resultantes. A preparação usa runner efêmero ARM64 sem credenciais de produção. A transferência e a troca de serviços permanecem condicionadas ao preflight atual de 0134 e à revisão da janela.

## Conferência do pacote candidato

A CI 47688665451, tentativa 1, produziu o artefato 16003988925 com duas imagens linux/arm64 para a árvore 41844a14, a partir da API ARM64 da origem protegida d59ad966. O build no GitHub ocorreu sem credenciais de produção. A preparação do preflight deve usar o bundle e os IDs conferidos nessa execução, o journal publicado de 0134 e a prova de restore 47687815746. Revalidar a identidade exata da API em execução e o par API/web antes da janela.

A tarefa 3.1 permanece aberta até o perfil de execução provar que esse pacote substitui somente API e web em 0134, reconhece os originais preservados e bloqueia desvios de schema, imagem ou fingerprint. A autorização de deploy e a conversão da carteira seguem em etapas próprias.
A verificação independente do artefato baixado conferiu o digest do bundle, a base da API e os digests das configurações das duas imagens dentro do tar, seus labels de revisão e target e a arquitetura ARM64. A extração temporária local foi removida. O recibo bundle_verified e as entradas do preflight foram preservados fora do checkout.

## Ensaio local da troca e do retorno dos originais

O verificador local scripts/owner_wallet_release_preflight.py vincula a origem publicada, o pacote de dois serviços, o restore verificado e a observação do runtime ao fingerprint. Ele verifica os recibos de troca e retorno sem emitir comandos de alteração. Os vínculos dos oito serviços retidos permanecem exatos. Os dois originais reiniciados são reconhecidos pelos IDs, imagens e projeções estáveis de ciclo de vida, já usadas pelo canal pós-B1, com evidência própria para endereços dinâmicos que mudam no Docker ao parar e iniciar um container.

O ensaio local substituiu dois containers sintéticos, comprovou os horários de início dos oito pares, retornou aos IDs originais e removeu os doze containers temporários. Cada container usou rede none, root filesystem somente leitura, sem volume e sem porta publicada. Schema, carteira, HTTP e backup do ensaio eram fixtures. A primeira tentativa mostrou que o digest completo de rede de um alvo parado difere mesmo com a configuração preservada. A nova validação conservou a comparação integral para os pares e usou a projeção de ciclo de vida apenas nos alvos. O recibo privado é owner-wallet-api-web-switch-rehearsal.json.

Pendências da 3.1 incluem atualizar a observação do Oracle, autenticar também os modelos candidatos no host e vincular o fingerprint ao canal operacional aprovado. O verificador e o ensaio sintético ainda não constituem o executor de publicação.

## Inventário atualizado do Oracle

Após autorização, a leitura independente confirmou as identidades e os digests de configuração dos dez serviços contra o journal 47639941132, schema 20261204_0134 e HTTP 200 local e público. A carteira própria permanece ilimitada, com saldo contábil zero e sem operações ou reservas pendentes nas categorias avaliadas. A apuração agregada consta do recibo privado. Nenhum dado da carteira foi alterado.

O recibo privado owner-wallet-0134-runtime-inventory-6a48b17c6bb5.json liga a observação ao bundle e ao restore 47687815746. Seu fingerprint de evidências identifica o inventário e não equivale ao preflight final do executor. A preparação de modelos exige aprovação própria se incluir carregar as candidatas no daemon compartilhado. A execução da troca e a conversão permanecem separadas.

A comparação independente entre o bundle publicado e o candidato confirmou que nenhuma configuração padrão da API ou da web divergente foi introduzida, à exceção dos labels de release esperados. A API candidata acrescenta uma camada sobre as camadas exatas da API publicada. O recibo privado é owner-wallet-0134-image-defaults-comparison.json. Os arquivos temporários da comparação foram removidos.

O par candidato foi empacotado com tags latest do formato legado. Antes de importar no daemon compartilhado, preparar um artefato de estágio com referências exclusivas da entrega, verificar que os IDs completos das imagens são idênticos aos do bundle aprovado e conferir que as tags em uso permanecem intactas. O modelo do executor ainda precisa vincular a configuração efetiva de cada serviço e a prova de rollback sob a trava operacional.

## Estágio isolado e limpeza imediata

O proprietário autorizou o preparo isolado após revisão do executor. Derivar o arquivo de estágio do bundle verificado trocando somente metadados de referência OCI/Docker, com tags próprias do SHA. Vincular seu digest, os IDs e a origem ao recibo. Antes e depois da importação, conferir os vínculos ativos e as tags em uso. A validação de modelos usa somente API e web, sem alterar containers de atendimento. Confirmar o schema 0134 e os healthchecks após o preparo. Após aprovação da validação do estágio, remover os temporários redundantes do próprio estágio e preservar as imagens candidatas identificadas enquanto forem necessárias ao deploy, bem como as evidências e os originais de rollback.

O estágio do candidato 41844a14 foi concluído no Oracle sob a trava de release. Os dois IDs de imagem coincidiram com o bundle aprovado, as tags exclusivas foram verificadas e os digests dos modelos resolvidos corresponderam à leitura prospectiva. A API, web e os outros oito serviços preservaram seus IDs, configurações e horários de início. PostgreSQL permaneceu em 0134, com HTTP 200 local e público.

A verificação independente confirmou as candidatas presentes e a ausência do diretório temporário do estágio no servidor. A cópia derivada local redundante de 204.123.446 bytes também foi removida após a verificação do hash. Mantidos o bundle original, os recibos, a cópia global, as tags de estágio necessárias e os originais de retorno. Recibo privado owner-wallet-stage-41844a14-oracle-verified.json.

No ensaio local Docker Desktop apresentou o OCI descriptor como identificador. O teste validou a associação de cada descriptor ao digest de configuração e removeu apenas as tags de ensaio. O Oracle apresentou os IDs de configuração previstos. O estágio ainda não constitui a autorização ou execução da troca, nem converteu a carteira. A limpeza final da entrega permanece na tarefa 3.3.

## Janela de troca de API e web

A seleção 41844a14 reúne inventário, artefato, restore e os dois modelos verificados no Oracle no fingerprint fc316982d5422505c7299a5460c0ffe421fb9cc373e27cb64a8050fe0462f3b6. Esse seletor é de evidências. O executor de troca deve consumir o seletor e repetir os gates sob a trava antes de qualquer parada.

A janela cobre API e web em markina.pickyourpic.com.br, HTTPS 443, com a entrada local existente 127.0.0.1:8080. Pode haver breve indisponibilidade durante a troca. O plano mantém os oito pares, rede, volumes e schema 0134. Preservar os dois originais, verificar API antes de web e conferir HTTP local e público ao final. Em falha, preservar o journal e os candidatos, verificar o estado e usar o retorno autorizado aos dois IDs originais, mantendo o banco. A conversão da carteira permanece separada.
A sequência de troca foi implementada e testada localmente contra um adaptador sintético. Ela requer autorização vinculada ao fingerprint, revalida as evidências sob trava, registra intenção antes dos efeitos e exige saúde da API antes de iniciar a web. A verificação final exige schema, carteira e oito serviços preservados. As regressões provaram recusa sem troca por autorização ou inventário divergentes e interrupção antes da web quando a API falha. 32 testes focados aprovados e um skip. O adaptador do Oracle ainda precisa ligar os comandos Docker e o journal persistente ao canal protegido, com validação de recuperação antes da janela.
O journal persistente foi preparado com arquivo exclusivo por fingerprint, append e fsync. O plano de retorno aceita apenas os IDs e nomes comprovados. As regressões locais cobrem original ativo, original parado, original retido, candidata ativa e recusa de ocupante desconhecido. O vínculo ao executor Docker e a autenticação do canal de publicação continuam pendentes.

## Executor Docker e revisão protegida

O adaptador reconstrói os dois modelos sob a trava comum, prova os digests contra o estágio, confirma a identidade das redes e registra intenções antes dos efeitos. Para cada serviço, para e preserva o original, cria a candidata com nome operacional, registra seu ID e valida a saúde. A API é validada antes de iniciar a web. O Nginx existente passa pelo teste de configuração e por reload ao final, pois a rota da API usa resolução estática no processo. O ID, configuração e horário de início do proxy são verificados junto com os demais pares.

O teste local no Docker aplicou as duas trocas e restaurou os originais com base nos IDs e no journal, preservou os oito pares e removeu os 12 containers e a rede interna descartável. O ensaio não envolveu o runtime, o banco ou dados reais do Oracle. O canal dedicado oferece preflight, publicação, inventário de recuperação e recuperação, com revisão production e verificação de SHA/fingerprint no host. O programa privado do fingerprint fc316982d5422505c7299a5460c0ffe421fb9cc373e27cb64a8050fe0462f3b6 está preparado localmente e ainda precisa de provisionamento autorizado. A recuperação falha fechada se uma criação foi tentada e o ID da candidata não ficou registrado.

A main avançou para c20d1b32 pelo PR 514 da Visão geral, com mudanças em API e web. O commit de suporte pode avançar sobre essa base. As imagens 41844a14 já preparadas continuam limitadas à carteira. A ordem das publicações deve ser decidida antes da janela, e trocar sobre uma origem diferente exige revalidar ou reconstruir o pacote. Nenhuma mudança da Visão geral foi incorporada às imagens preparadas da carteira.

## Vínculo do candidato conjunto ao executor integrado

A janela conjunta substitui a sequência de duas publicações. O pacote c20d1b32 do run 47701363924 inclui as duas entregas. O executor #515 integrou em 345ebc7994ba92249880e998b496ad8f1a4fef78. Durante a preparação local, identificamos que o modelo de API usava o SHA fixo da carteira anterior como APP_VERSION. A task 3.1 exige reconstruir o modelo com o SHA candidato comprovado pelo plano e pelas imagens, com a revisão de suporte fixada na main e o candidato integrado por ancestralidade. Alvo divergente deve ser recusado antes de transferir ou carregar imagens. As provas de aplicação e restore já válidas seguem reutilizáveis.
