# Validação da preparação

Em 12/12/2026, a main remota continuava em `1d7fa4710de1e44070e809e8e5df1065f01545c8`, com CI aprovada na execução 48919299927.

- PostgreSQL 17.12 sintético em loopback. Passaram três testes da expansão: SQL representativo do catálogo antigo com leitura e escrita antes/depois das colunas opcionais, recusa por lock de escritor ativo e rollback após falha após a primeira coluna. Os testes conferem a versão Alembic e o catálogo após rollback. A configuração também confirma o hash normalizado e o elo exato da migration.
- Passaram seis testes do núcleo de execução com adaptador simulado. Exercitam as recusas de aprovação, divergência de inventário, schema, manifesto e backup, a ordem da publicação e a recuperação que conserva 0137.
- Ruff passou para os quatro arquivos Python da mudança.

## Pendências

A task 1.1 continua aberta. O contrato SQL está provado. Falta a prova com imagens representativas da API e dos workers anteriores e candidatos. O engine Docker Desktop Linux estava indisponível no executor Windows.

O proprietário autorizou a implementação do ponto de entrada dedicado. A change possui workflow manual, aprovação pelo GitHub, carregador de blobs do SHA integrado, inventário, manifesto, preparo de candidatos, backup, journal, expansão e troca/recuperação de API e web. Os testes locais de autorização e transições com efeitos simulados passaram. O caminho privilegiado ainda depende de revisão e validação do transporte e das imagens. A operação publish recusa a ausência de compatibility.json revisado para o produto e as imagens de origem; esse recibo ainda não existe.

A task 1.3 continua aberta. A entrada histórica é 127.0.0.1:8080 e o domínio histórico é markina.pickyourpic.com.br. A conferência ao vivo, a janela, a aprovação da expansão com serviços ativos e a operação de produção continuam pendentes.

A rodada do adaptador dedicado passou com 56 testes locais de autorização, transições e política de CI, lint Python 3.10 e validação do SHA de produto. O workflow tem apenas disparo manual em main e a CI da branch será executada com operação none. A verificação Docker e a prova de compatibilidade em imagens continuam pendentes. Os gates de inventário e publicação ainda não foram exercitados no Oracle.

A prova sintética em CI usa runner GitHub ARM64, rede Docker interna e PostgreSQL descartável. O workflow do PR reconstrói a origem e o produto de SHAs fixos. A prova cobre expansão, leitura e escrita dos dois ORMs, importação de workers e smoke HTTP. O resultado será associado ao run do PR. A comparação com os IDs das imagens reais e o recibo de compatibilidade permanecem pendentes.
