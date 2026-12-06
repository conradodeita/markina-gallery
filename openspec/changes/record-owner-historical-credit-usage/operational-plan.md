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
