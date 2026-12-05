## 1. Catálogo global

- [x] 1.1 Adaptar catálogo e formulários de pacote no ramo do proprietário.
- [x] 1.2 Validar visualização desktop e mobile, criação/edição interceptadas e separação do modo fotógrafo.

- Edge em 1440 px editou um pacote via PUT interceptado; em 390 px criou a partir do catálogo vazio via POST interceptado; em 320 px carregou o modo fotógrafo sem apresentar confirmação global. As mutações sintéticas mantiveram intenção e fatores. Nenhuma rolagem horizontal.
- Vitest passou 11 testes da página e checkout de créditos. TypeScript, ESLint, OpenSpec estrito, diff-check e a verificação de segredos passaram.

## 2. Carteiras, revisões e recuperação de mídia

- [x] 2.1 Adaptar busca e operações de carteira, fila e histórico de revisão e acompanhamento da recuperação.
- [x] 2.2 Validar desktop e mobile, estados, escopo e confirmação com respostas interceptadas.

- Edge em 1440 px selecionou a carteira e simulou concessão e revogação da origem indicada. Em 390 px verificou os controles da revisão e simulou decisão com justificativa. Em 320 px simulou nova tentativa de recuperação com fatores, prazo de origem e identificador da intenção, e leu o estado na fila. Requisições interceptadas e sem rolagem horizontal.
- Vitest passou 53 testes de créditos, console e PWA. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.

## 3. Shell Stitch da rota Créditos

- [x] 3.1 Integrar a rota compartilhada ao shell Dourado Claro com contexto neutro, preservando a divisão por capability e os controles do fotógrafo/proprietário.
- [x] 3.2 Validar desktop e celular, ambos os ramos de capability, autorização negada, tema e teclado; executar testes dirigidos, lint, typecheck, build e revisar código/estilos diretamente substituídos.

- Chrome local com API sintética verificou o modo proprietário em desktop e, via CDP, em 390 e 320 px. `innerWidth` e `documentElement.scrollWidth` coincidiram nas duas larguras. Captura em tema escuro mostrou cabeçalho neutro, navegação recolhível, título global e cartões. O ramo fotógrafo e respostas sem autorização continuam cobertos pelos testes de página e pela evidência visual anterior desta change; nenhuma operação financeira real foi executada.
- Vitest dirigido passou 21 testes em quatro arquivos, incluindo a seleção de contexto neutro e menu por teclado. ESLint dirigido, TypeScript, build Next 16.4.5, OpenSpec estrito e `git diff --check` passaram. A prévia sintética não valida cobranças ou carteira de produção.
