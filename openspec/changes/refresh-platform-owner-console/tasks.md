## 1. Inventário e diretório global

- [x] 1.1 Mapear as superfícies do proprietário e avaliar a correspondência com o catálogo Stitch.
- [x] 1.2 Adaptar o diretório e o resumo preservando capability, consulta explícita, estados e dados autorizados.
- [x] 1.3 Validar desktop e celular com dados sintéticos, autorização negada, busca, vazio, paginação e consulta do resumo.

- O inventário confirmou 45 registros no Stitch sem referência explícita a uma superfície owner-only, uma rota exclusiva com 11 áreas e uma variante de créditos em rota compartilhada. O recorte cobre diretório e resumo.
- Edge em 1440 px verificou listagem explícita, paginação e resumo selecionado. Em 390 px, verificou erro, vazio, nova consulta, nome/e-mail longos e resumo. Em 320 px, o contexto sem capability abriu somente o aviso, sem consultar o diretório ou fontes. As chamadas foram GETs sintéticos, sem rolagem horizontal.
- Vitest passou 78 testes em 16 arquivos relacionados ao console e à carteira. A revalidação dirigida do console passou sete testes. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.

## 2. Auditoria e armazenamento externo

- [x] 2.1 Aplicar a composição visual aos eventos de auditoria e aos registros de armazenamento, incluindo a apresentação do formulário protegido de conexão.
- [x] 2.2 Validar desktop e celular com consulta/vazio de auditoria, registros de Drive, indisponibilidade e nenhuma operação externa.

- Edge em 1440, 390 e 320 px verificou auditoria acionada explicitamente, evento com SHA-256, vazio, cota observada, reautorização e fonte indisponível. Apenas GETs sintéticos, sem navegação externa ou rolagem horizontal.
- Vitest passou 12 testes de console, conexão e PWA. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.

## 3. Termos e histórico de aceite

- [x] 3.1 Adaptar edição e publicação explícita dos Termos e o histórico por conta.
- [x] 3.2 Validar em desktop e celular rascunho, prévia, publicação e protocolos com respostas interceptadas.

- Edge em 1440 px abriu a prévia e confirmou a separação do PUT de rascunho e POST protegido pelo aceite, revisão, senha e TOTP, todos interceptados. Em 390 e 320 px, examinou o protocolo da conta, UTC e hash longo, sem escrita. As três larguras ficaram sem rolagem horizontal.
- Vitest passou nove testes de console e Termos. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.

## 4. Endereço e disponibilidade da conta

- [x] 4.1 Adaptar os formulários, observações e estados de liberação, suspensão e reativação.
- [x] 4.2 Validar desktop e celular com respostas sintéticas, preservando fatores, confirmação e ausência de ação para conta encerrada.

- Edge em 1440 px impediu submissão antes da confirmação e enviou somente a intenção sintética de hostname com SHA-256 e precondições. Em 390 px, confirmou suspensão e reativação com estados esperados e POSTs interceptados. Em 320 px, ocultou a ação comum na conta encerrada. Zero rolagem horizontal e nenhuma alteração real.
- Vitest passou 21 testes de console, recuperação e encerramento. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.

## 5. Suporte ao autenticador e recuperação assistida

- [x] 5.1 Adaptar os painéis de suporte, estados e ações protegidas preservando seus contratos.
- [x] 5.2 Validar desktop e celular com respostas sintéticas, consulta sob demanda, operações interceptadas e caso indisponível.

- Edge em 1440 px verificou consulta explícita, contato mascarado e revogação sintética com motivo, versão e fatores. Em 390 px, confirmou a ação somente após confirmação simulada do novo e-mail. Em 320 px, verificou a indisponibilidade sem ação de conclusão. Somente POSTs esperados interceptados, sem envio real nem rolagem horizontal.
- Vitest passou 13 testes de suporte e console. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.

## 6. Ciclo de encerramento e recuperação

- [x] 6.1 Adaptar resumo, histórico, recuperação e controle da exclusão mantendo gates e dados retornados.
- [x] 6.2 Validar em desktop e celular ciclo disponível, bloqueado e progresso com fixtures interceptadas.

- Edge em 1440 px confirmou a recuperação com prazo e fatores em POST interceptado e o estado retornado do lote. Em 390 px, verificou 1 de 4 arquivos, erro sanitizado e reabertura bloqueada. Em 320 px, confirmou que o estado em encerramento não oferece solicitação de recuperação. Zero rolagem horizontal e nenhuma operação real.
- Vitest passou 35 testes de Console, navegação e PWA, incluindo os gates de exclusão e progresso. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.

## 7. Shell Stitch da Plataforma

- [x] 7.1 Substituir o `admin-frame` legado na rota Plataforma por uma variante de proprietário do shell Dourado Claro, com navegação lateral e cabeçalho próprios; preservar capability, consulta explícita e todos os formulários existentes.
- [x] 7.2 Validar a rota em desktop e celular, com acesso permitido e negado, tema claro/escuro, navegação por teclado, testes dirigidos, lint, typecheck, build e revisão de estilos/consumidores diretamente afetados. Registrar a diferença entre prévia sintética e operação real.

- Chrome local com API sintética verificou a rota em desktop e a navegação móvel em 390 px. Em viewport emulado por CDP de 390 e 320 px, `innerWidth` e `documentElement.scrollWidth` coincidiram nas duas larguras; a captura em 320 px mostrou a busca, o cabeçalho e o diretório sem corte. Tema claro foi inspecionado no navegador; o tema escuro foi capturado no CDP. A prévia usa apenas respostas sintéticas e não demonstra estado real do servidor nem backup em produção.
- Vitest dirigido passou 21 testes em quatro arquivos, incluindo gate `read_console`, revalidação, contexto da rota e abertura/fechamento do menu por Enter e Espaço. ESLint dirigido, TypeScript, build Next 16.4.5, OpenSpec estrito e `git diff --check` passaram. Os estilos novos e os consumidores diretos do shell foram revisados; a composição futura com os recibos PostgreSQL da #443 ainda exige integração separada.

## 8. Integração com a B1 publicada — 04/12/2026

Plano, limites e critérios em `integration-b1.md`.

- [x] 8.1 Compor localmente a UI #458 e a evolução de Aparência em `bind-tenant-appearance-palettes` sobre a B1 atual, preservando contratos e arquivos alheios. Fonte de dez paletas identificada e portada; hashes da fonte, fechamento B1 e hotfixes conferidos. Evidência em `integration-b1.md`.
- [x] 8.2 Executar validações funcionais e de qualidade da composição, revisar diff/segredos e registrar evidências. Contratos dirigidos, build/TypeScript/lint, contraste e prova PostgreSQL 0134 A/B passaram; limites, skips e gates operacionais em `integration-b1.md`.
- [ ] 8.3 Disponibilizar e conferir prévia navegável da nova composição com fixtures explicitamente identificadas.
- [x] 8.4 Publicar somente o commit da integração em branch de trabalho após gates locais e obter CI do SHA exato; aguardar resultado quando for a única pendência. PR draft #508, SHA `6fbdc4a7b265c275833c96500641538e15fb8ba8`, CI #1687/run 47453615925 concluído com sucesso e conferido após o proprietário trazer o resultado. Evidência e limites em integration-b1.md; sem merge/deploy.
- [ ] 8.5 Publicar a UI integrada somente após CI/revisão, inventário/plano de impacto e autorização operacional aplicável, por canal compatível com a base publicada 0133 e a migration aditiva 0134 de Aparência; verificar as telas autenticadas.
