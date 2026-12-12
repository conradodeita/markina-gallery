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

Em 12/12/2026, o proprietário autorizou transferir temporariamente as imagens da API, do frontend e dos workers para um runner ARM64 isolado, exclusivamente para o ensaio com dados sintéticos. O repositório GitHub é público e o ambiente production-preflight aceita apenas main. O exportador SSH restrito existente aceita API e web e encaminha seus arquivos ao mecanismo de artefatos do repositório. O repositório não dispõe de runner próprio. Falta um canal privado até um runner ARM64 isolado que também possa receber as imagens dos workers. Nenhuma imagem foi transferida nesta etapa.

O proprietário solicitou preservar os recursos temporários do ensaio até que o deploy em produção seja concluído com sucesso e verificado. Depois dessa condição, higienizar somente a VM dedicada e os arquivos descartáveis criados para o ensaio, preservando os recibos e as evidências da publicação.

## Ensaio dos binários em ambiente local isolado

O runner privado foi preparado como VM Debian ARM64 em QEMU, com disco LUKS, daemon Docker exclusivo e SSH explícito em loopback. A VM foi inicializada numa distribuição WSL2 dedicada sem montagem dos discos do Windows. As dependências públicas foram preparadas antes de reiniciar com o bloqueio de saída do QEMU. O isolamento, a indisponibilidade de acesso externo e a ausência de montagens compartilhadas foram conferidos antes da transferência autorizada.

A transferência lê apenas as imagens por ID via SSH, com inspeção dos contêineres ativos antes e depois da leitura. Ela não exporta arquivos de configuração, containers em execução, volumes ou dados de banco. A execução fica vinculada ao suporte `f2d9252bc1876c1ec5c9b4bd39c7cc5754e2fc39` e ao produto `1d7fa4710de1e44070e809e8e5df1065f01545c8`. A prova final requer confirmação dos sete IDs no guest e conclusão das verificações do catálogo após a expansão em PostgreSQL sintético.

Na VM offline, a checagem isolada da imagem candidata de API confirmou o grafo Alembic 0137 e importou os módulos da API, do catálogo e do worker facial. O grafo foi verificado em 189 s e as importações terminaram em 295,7 s. A checagem usou 2 vCPUs e 768 MiB apenas no ensaio emulado. A execução completa foi retomada com margens maiores no ambiente de teste. O recibo de compatibilidade segue pendente até a prova em PostgreSQL e as verificações das demais imagens.

A prova local dos binários exatos concluiu as verificações do PostgreSQL e HTTP. O journal da unidade pyp-catalog-0137-db-proof terminou success com DATABASE_EXACT_PROOF_PASSED, importando os cinco workers e lendo o schema 0137, além das leituras/escritas das APIs antiga e candidata. A unidade pyp-catalog-0137-http-proof terminou success com PREVIOUS_HTTP_PAIR_PASSED e CANDIDATE_HTTP_PAIR_PASSED.

API candidata sha256:3d44059222789292270eccb8d55b7577b3bdbb07fdba6ca0a711fbc4b44d8871, prova 3a90dbc9ffe32b964fde7af71c385e8bff5e11d40fd8a63f61141933ea018712. Web candidata sha256:e08db5e851e4edec484985e2ece114b94211b4c243e73a2e244cc50cf3c51a89, prova 08bab777d4b73acd99750cf90fd6ed8be69be7e120561bf25dea33677a15bfe9. Os recibos e o journal foram preservados no runner local. A checagem dos workers cobre importação e leitura PostgreSQL com dados sintéticos. O gate de publicação ainda exige recibo revisado no formato aceito pelo contrato, inventário atualizado e autorização operacional específica. O ensaio foi local e não produz um ci_run próprio.

O recibo compatibility.json foi preenchido a partir da prova local dos binários exatos. O campo ci_run aponta para a CI do código de suporte f2d9252b. A execução dos binários ocorreu na VM local, conforme local-compatibility-evidence.json. O recibo está sujeito à revisão humana do PR antes da integração. Os hashes dos três arquivos de evidência preservados permitem conferir a origem dos resultados. A task 1.1 foi concluída com a evidência de rollback por contenção, leituras/escritas do catálogo e smoke HTTP.

A revisão do caminho normal de recuperação reproduziu recovery_inventory_changed porque o adaptador passava journal e fingerprint na ordem inversa. O teste exerce dispatch com o núcleo de recuperação real, falhou antes da correção e passou após ajustar a ordem. Passaram 19 testes e Ruff alvo Python 3.10. A prova das imagens segue válida porque a correção afeta o adaptador do host.
