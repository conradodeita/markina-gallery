# Tasks

## 0. Integração à B1 — 04/12/2026

- [x] 0.1 Reconciliar a fonte local identificada pelo proprietário com a UI #458 e os hotfixes publicados, preservando a worktree fonte e a publicação B1. Fonte congelada por hash e hotfixes ativos conferidos; ver `../refresh-platform-owner-console/integration-b1.md`.
- [x] 0.2 Encadear a migration aditiva de paleta após 0133 e provar o schema e o roundtrip A/B em alvo PostgreSQL local descartável, preservando gates da B1 encerrada. Prova 0134 A/B, enum e cleanup passou; helper B1 continua recusando outro head antes do banco.
- [x] 0.3 Revalidar contratos tenant-scoped, modal, bootstrap, contraste, layout e build na composição final; registrar limites visuais e operacionais. Validações locais aprovadas; conferência visual e leitor de tela reais continuam pendentes na task 3.3 e nos gates de publicação.

## 1. Contratos e persistência

- [x] 1.1 Inspecionar persistência tenant-scoped existente e escolher o armazenamento proprietário da paleta; registrar modelo de autorização e retorno público allowlisted.
- [x] 1.2 Implementar armazenamento enum por tenant com default neutro, migration aditiva se necessária, endpoint autenticado do fotógrafo e campo público restrito à resposta de galeria.
- [x] 1.3 Cobrir validação enum, isolamento entre tenants, default legado e resposta pública sem vazamento de configurações.

## 2. Tokens e acessibilidade

- [x] 2.1 Criar dez famílias de tokens com variações claro/escuro e pares semânticos para superfícies/textos/ações/estados, preservando mídia sem filtros.
- [x] 2.2 Calcular contraste de todas as combinações para texto normal ≥4.5:1 e texto grande/indicadores essenciais ≥3:1; ajustar cores e registrar evidência. A verificação inclui texto principal/secundário, marca, quatro estados semânticos, botões, bordas, foco, controles desabilitados e texto sobre fotografia. Mínimos atuais: normal 9,92:1; secundário 6,28:1; marca 5,40:1; estados 4,71:1; texto em botões 6,10:1; bordas 3,09:1; foco 5,95:1; texto em imagem 7,02:1. Ver `validation-results.md`.

## 3. Interface

- [x] 3.1 Substituir dropdown por modal responsivo com cartões/previews de dez paletas e seleção persistida pelo fotógrafo.
- [x] 3.2 Limitar controle do cliente a claro/escuro, aplicar paleta por galeria/tenant e manter modo local do cliente entre tenants.
- [ ] 3.3 Validar teclado, leitor de tela, largura móvel/desktop, falha de persistência e ausência de flash em bootstrap. Teclado, semântica ARIA e falha recuperável são cobertos pelos testes focados. Em 29/11/2026, a interface foi inspecionada em janela desktop de 1036×672 e em emulação responsiva 390×844: o modal mostra as dez paletas, usa duas colunas no viewport móvel, rolagem interna e rodapé visível, sem corte horizontal aparente; o foco do teclado ficou visível. O modo Claro/Escuro é inicializado antes do primeiro paint. Para shells autenticados, seguir as decisões 9–10 do `design.md` e provar com SSR que a paleta allowlisted entra no `<head>` antes do `SessionBoundary`, sem substituir o gate nem vazar Cookie/configuração na hidratação; páginas públicas por capability aplicam a paleta após a leitura autorizada da galeria. A validação manual do anúncio do modal por leitor de tela permanece pendente; ver `validation-results.md`.
  - **Modo inicial e legado:** o bootstrap usa Claro sem escolha explícita, ignora `system` legado mesmo se o dispositivo preferir Escuro e não apaga a chave; apenas seleção explícita Claro/Escuro troca o modo.
  - **Evidência local — 30/11/2026:** `frontend/app/theme-control.test.tsx` cobre preferência ausente com dispositivo em Escuro e valor legado `system`, incluindo modo Claro, ausência de atualização por mudança do sistema e preservação da chave legada. O teste focal passou 12/12; ESLint passou nos três arquivos TypeScript alterados. A confirmação com leitor de tela real continua pendente.

## 4. Integração e documentação

- [x] 4.1 Integrar nos shells Stitch de painel e galerias, revisar diff, OpenSpec e contratos afetados; executar verificações focadas, typecheck, lint e build aplicáveis. A integração foi revisada e os helpers `calculateWatermarkPreviewFontSize` e `Trend` foram extraídos, sem alterar seus corpos, para módulos adjacentes aos `page.tsx` do App Router; somente as páginas e os testes eram consumidores. Testes focados, `npx tsc --noEmit`, ESLint direcionado, validação OpenSpec estrita e build Webpack completo passaram; o arquivo do Monitor passou isoladamente 21/21 após uma falha intermitente na execução agrupada. Evidência e o aviso preexistente de ESLint estão em `validation-results.md`.
- [x] 4.2 Atualizar evidência, limites e instruções de migração/rollback; deixar change aberta para revisão humana antes de sincronizar specs/arquivar. A migration é aditiva; rollback de código mantém a coluna e os valores neutros, sem downgrade destrutivo. Evidência e limitações estão em `validation-results.md`; a change permanece aberta para revisão humana.
