# Validação da preparação

Em 12/12/2026, a main remota continuava em `1d7fa4710de1e44070e809e8e5df1065f01545c8`, com CI aprovada na execução 48919299927.

- PostgreSQL 17.12 sintético em loopback. Passaram três testes da expansão: SQL representativo do catálogo antigo com leitura e escrita antes/depois das colunas opcionais, recusa por lock de escritor ativo e rollback após falha após a primeira coluna. Os testes conferem a versão Alembic e o catálogo após rollback. A configuração também confirma o hash normalizado e o elo exato da migration.
- Passaram seis testes do núcleo de execução com adaptador simulado. Exercitam as recusas de aprovação, divergência de inventário, schema, manifesto e backup, a ordem da publicação e a recuperação que conserva 0137.
- Ruff passou para os quatro arquivos Python da mudança.

## Pendências

A task 1.1 continua aberta. O contrato SQL e o ensaio com imagens representativas passaram. A comprovação com os binários exatos e a revisão do recibo continuam pendentes. O engine Docker Desktop Linux permanecia indisponível no executor Windows.

O proprietário autorizou a implementação do ponto de entrada dedicado. A change possui workflow manual, aprovação pelo GitHub, carregador de blobs do SHA integrado, inventário, manifesto, preparo de candidatos, backup, journal, expansão e troca/recuperação de API e web. Os testes locais de autorização e transições com efeitos simulados passaram. O caminho privilegiado ainda depende de revisão e validação do transporte e das imagens. A operação publish recusa a ausência de compatibility.json revisado para o produto e as imagens de origem; esse recibo ainda não existe.

A task 1.3 continua aberta. A consulta preliminar confirmou a entrada e o schema. O inventário protegido com fingerprint, a janela e a aprovação da expansão com serviços ativos continuam pendentes.

A rodada do adaptador dedicado passou com 56 testes locais de autorização, transições e política de CI, lint Python 3.10 e validação do SHA de produto. O workflow tem apenas disparo manual em main e a CI da branch será executada com operação none. A verificação Docker e a prova de compatibilidade em imagens continuam pendentes. Os gates de inventário e publicação ainda não foram exercitados no Oracle.

A prova sintética em CI usa runner GitHub ARM64, rede Docker interna e PostgreSQL descartável. O workflow do PR reconstrói a origem e o produto de SHAs fixos. A prova cobre expansão, leitura e escrita dos dois ORMs, importação de workers e smoke HTTP. O ensaio passou na [execução ARM64 48965535905](https://github.com/conradodeita/markina-gallery/actions/runs/48965535905), e a [CI do PR 48965535934](https://github.com/conradodeita/markina-gallery/actions/runs/48965535934) também passou, ambas no SHA 35110cf580996795d83a11c0b4371d8e74894f38. A comparação com os IDs das imagens reais e o recibo de compatibilidade permanecem pendentes.

Em 12/12/2026, a consulta somente leitura ao Oracle confirmou API e web em execução com os IDs de origem fixados no contrato. As duas imagens locais estão sem RepoDigests. O Nginx expõe apenas 127.0.0.1:8080 e /healthz respondeu ok tanto nesse endereço quanto via HTTPS público em markina.pickyourpic.com.br. Uma consulta PostgreSQL em transação somente leitura retornou `20261209_0136`. Nenhuma configuração do PostgreSQL foi alterada.

## Revisão local do publicador

O teste do bootstrap com Python sem pacotes de aplicação reproduziu `credit_catalog_0137_bootstrap_failed` antes da validação da entrada. O executor do host importava as constantes da migration, fora da lista de módulos do carregador e dependente de Alembic e SQLAlchemy. O executor passou a importar as constantes do contrato já carregado. A regressão agora chega à validação da entrada e recusa a solicitação vazia com o código esperado.

O verificador da imagem candidata passava um caminho textual ao Alembic e reproduzia `TypeError` antes da leitura do grafo. A conversão para `Path` passou a ocorrer no ponto de entrada comum. Com caminho textual e os módulos do backend disponíveis, a validação confirmou o elo 0136 → 0137 e o hash normalizado. A revisão enfocou as duas fronteiras afetadas e preservou os consumidores restantes. Passaram 18 testes locais de autorização, bootstrap, transições e política de CI, além do Ruff com alvo Python 3.10.

## Evidências restantes para publicação

O release anterior não disponibilizou artefatos de imagem no GitHub, e a busca de referências API/web no canal restrito não encontrou bundles vigentes. O canal histórico contempla API e web. O ensaio dos workers exige também obter as imagens exatas dos consumidores pertinentes. A obtenção dos binários para o ensaio deverá usar um destino temporário isolado aprovado e registrar os IDs de origem e as provas dos candidatos. Usar apenas PostgreSQL e dados sintéticos no ensaio. Registrar o recibo revisado depois das verificações dos binários e antes da seleção de publish.

O inventário protegido deverá reconfirmar os IDs, a porta de entrada, o domínio, o schema, os demais serviços e o fingerprint após preparar os candidatos. O plano preserva o proxy e os demais serviços, exige backup verificado e limita a expansão a uma transação com prazo de lock de 250 ms e timeout por instrução de 2 s. A troca de API/web pode interromper requisições brevemente. Se houver contenção, recusar a troca. Se a expansão terminar e a troca falhar, encaminhar o inventário de recuperação para revisão e preservar o schema 0137 ao restaurar o par anterior compatível mediante aprovação específica.
