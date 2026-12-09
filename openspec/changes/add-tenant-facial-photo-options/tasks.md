# Tasks

## 1. Preferências do tenant e API administrativa

- [x] 1.1 Adicionar a expansão de schema e os defaults dos dois campos. Verificar em PostgreSQL isolado o upgrade a partir de 0135, a preservação dos tenants existentes, os defaults em novos tenants e as verificações de schema corrente, sem alterar contratos históricos.
- [x] 1.2 Implementar leitura e gravação pelo administrador ativo e auditoria da alteração. Testar opções independentes, duas contas isoladas, persistência na reabertura, rejeição sem vínculo administrativo e ausência de dados pessoais na auditoria da preferência.

## 2. Disponibilidade e admissão do cliente

- [x] 2.1 Expor os campos na disponibilidade autenticada e validar o canal do novo envio antes de operações com referência, com revalidação sob lock na admissão. Testar as quatro combinações, pedido direto, valores ausentes ou inválidos, mudança concorrente, ausência de persistência em recusas e preservação de consentimento, revogação e resultado existente.
- [x] 2.2 Provar por regressão de API que o clique em rosto segue disponível sob os controles atuais mesmo com ambos os envios desabilitados, que consultas anteriores podem ser retomadas e que a disponibilidade de outro tenant não é exposta.

## 3. Configurações e fluxo do cliente

- [x] 3.1 Adicionar **Funcionalidades** na navegação de **Configurações**, com âncora própria, dois controles e confirmação de gravação. Testar estado inicial, alteração individual, erros de carregamento/gravação e interação com teclado.
- [x] 3.2 Mostrar somente as ações habilitadas, registrar a ação usada na referência e renderizar a frase exata no topo quando só houver consulta por região. Testar a matriz completa, câmera guiada, indisponibilidade sem seletor alternativo desabilitado, atualização com diálogo aberto e preservação de progresso e resultados por clique.

## 4. Fechamento da implementação local

- [x] 4.1 Rodar OpenSpec strict, lint, testes direcionados de backend e frontend, typecheck e build aplicáveis. Revisar diff e reaproveitamento das rotas e componentes existentes. Registrar comandos, resultados e limitações em documentação da change. Fazer conferência funcional em ambiente local com dados sintéticos, incluindo renderização mobile quando disponível.

## 5. Reconciliação da CI da integração

- [x] 5.1 Corrigir os seis cenários de CI que misturam o ORM atual de Tenant com schemas históricos: manter os ensaios de migration em suas revisões explícitas usando inserção histórica quando aplicável, atualizar apenas fixtures de runtime e demonstrações locais para o schema corrente, reforçar o contrato de colunas de Tenant, reproduzir e validar todos os casos afetados em PostgreSQL sintético, registrar evidências, enviar correção restrita ao PR #541 e confirmar a nova CI do SHA. Não alterar motor, workers ou migrations históricas.

Validação local da correção concluída: 20 testes PostgreSQL e cinco testes de guardas dos runners aprovados. CI `48381225372` aprovada para `ee9f2760aedefcd2abda993ae838b009230856aa`, incluindo os quatro shards de backend e os demais gates aplicáveis; evidências em `validation.md`. Implementação e reconciliação: 8/8 tarefas concluídas. Merge e publicação permanecem separados da aprovação local/CI.

## Workflow follow-up

- Proposta e spec aceitas pelo proprietário em 09/12/2026, com preservação expressa das buscas em funcionamento. A aprovação de implementação local é separada de merge, migration de produção, publicação e arquivamento.
- Antes de qualquer publicação autorizada, atualizar o inventário, verificar a expansão em relação ao runtime atual e planejar o corte com preservação dos workers faciais e do RawTherapee.
