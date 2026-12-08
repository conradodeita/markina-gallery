## 1. Evidência e preparação

- [x] 1.1 Confirmar a imagem ativa, a causa das falhas de ajuste, o consumo de créditos e a situação da quota em produção somente leitura.

Evidência em 08/12/2026, 07:59 BRT: 64 fontes confirmadas e debitadas, 64 fotos com prévias convencionais disponíveis e 64 falhas do ajuste. Imagem ativa do ajuste e worker geral `5c66ae1482a8…`, sem `rawtherapee-cli` no processo de ajuste. A quota atingiu 64 de 64 fontes, com 823.918.592 bytes registrados e 56,5% livres no volume. Tentativas adicionais receberam HTTP 503 e tiveram as reservas liberadas. Consultas restritas a agregados operacionais.
- [ ] 1.2 Preparar e validar o candidato ARM64 a partir do Dockerfile próprio e da revisão de produto verificada, com imagem sintética e limites do worker.

A CI da revisão integrada `7a04d089` passou no smoke RawTherapee nativo ARM64 (job `147289863596`). A compilação local em x86 confirmou o SHA-256 do AppImage, mas não o executou na emulação. O workflow dedicado prepara o artefato no ARM64 nativo, sem credenciais de produção. YAML, sintaxe do shell e 24 testes locais de contratos e política de release passaram. O recibo do artefato deve ser validado antes de marcar a tarefa.
- [x] 1.3 Registrar o inventário, o procedimento de publicação e a verificação de recuperação com escopo e rollback do worker.

O [procedimento](recovery.md) registra portas, saúde e limites observados, plano de impacto restrito ao worker, prova de identidade e rollback. A substituição em produção continua dependente de canal compatível e aprovação específica.

## 2. Publicação protegida e retomada

- [ ] 2.1 Após autorização específica, atualizar apenas o worker de ajustes, com identificação precisa do candidato, saúde e preservação integral dos demais serviços.
- [ ] 2.2 Após autorização de reprocessamento da pasta, reenfileirar os ajustes e confirmar que o fluxo de limpeza libera as vagas, que as prévias ajustadas ficam prontas e que a carteira registra apenas fontes efetivamente recebidas.
