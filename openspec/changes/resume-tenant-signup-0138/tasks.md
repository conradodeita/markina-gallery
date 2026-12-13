## 1. Diagnóstico e revisão

- [x] 1.1 Conferir estado recuperado, delimitar o ponto da falha e identificar o impedimento no contrato de publicação. Evidências no design e nas execuções 49145727983 e 49147236348.
- [x] 1.2 Revisar e aprovar o contrato de retomada e o vínculo entre a revisão que gerou o manifesto e a revisão executora. Desenho e vínculo de proveniência aprovados pelo proprietário.

## 2. Implementação e validação

- [x] 2.1 Reproduzir a falha de sonda em cenário controlado e validar sonda limitada com diagnóstico sanitizado. Servidor sintético excedeu o timeout da primeira sonda e respondeu à segunda no prazo.
- [x] 2.2 Implementar caminho de retomada protegido no schema 0138, com recusas por divergência e sem execução do migrador. Conferir código duplicado e preservar os perfis legados. 24 testes focados em Linux passaram. O hash do manifesto do preparo e o vínculo com os blobs da revisão integrada original conferiram.
- [x] 2.3 Ensaiar a retomada e sua recuperação na VM existente. Reutilizar os resultados de compatibilidade dos artefatos exatos quando a identidade e a proveniência forem comprovadas. Na VM ARM64 isolada, a API candidata com web anterior, o par candidato e o par anterior responderam com cadastro fechado no mesmo banco sintético 0138, sem DDL. Os cinco workers preservam a prova anterior no schema 0138. A ordem do executor, o backup como pré-condição e a ausência de chamada ao migrador foram verificados em testes com Docker/backup simulados. O laboratório não executa a aprovação GitHub nem o backup remoto de produção.
- [ ] 2.4 Integrar após revisão e CI. Apresentar inventário aprovado, janela de impacto, fingerprint e recuperação e executar somente após aprovação específica da publicação.
