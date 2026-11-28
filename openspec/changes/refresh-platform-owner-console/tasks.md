## 1. Inventário e diretório global

- [x] 1.1 Mapear as superfícies do proprietário e avaliar a correspondência com o catálogo Stitch.
- [x] 1.2 Adaptar o diretório e o resumo preservando capability, consulta explícita, estados e dados autorizados.
- [x] 1.3 Validar desktop e celular com dados sintéticos, autorização negada, busca, vazio, paginação e consulta do resumo.

- O inventário confirmou 45 registros no Stitch sem referência explícita a uma superfície owner-only, uma rota exclusiva com 11 áreas e uma variante de créditos em rota compartilhada. O recorte cobre diretório e resumo.
- Edge em 1440 px verificou listagem explícita, paginação e resumo selecionado. Em 390 px, verificou erro, vazio, nova consulta, nome/e-mail longos e resumo. Em 320 px, o contexto sem capability abriu somente o aviso, sem consultar o diretório ou fontes. As chamadas foram GETs sintéticos, sem rolagem horizontal.
- Vitest passou 78 testes em 16 arquivos relacionados ao console e à carteira. A revalidação dirigida do console passou sete testes. TypeScript, ESLint, OpenSpec estrito, diff-check e verificação de segredos passaram.
