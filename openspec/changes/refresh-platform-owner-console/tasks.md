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
