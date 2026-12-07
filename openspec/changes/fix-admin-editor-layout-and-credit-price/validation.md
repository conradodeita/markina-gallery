# Validação focal — quatro ajustes administrativos

## Referência e escopo

Main verificada na origem em `f5697b30eae99f4cabf449f5609de8b75ac33eac` (PR #516), usada para a worktree dedicada. Imagens API/web publicadas identificam `c20d1b32`, ambas saudáveis; verificação técnica read-only, sem fotos ou registros de clientes. Checkout raiz e trabalhos de carteira/capas preservados.

Conforme pedido do proprietário, validação limitada a frontend e fixtures locais, sem suíte backend, ensaio operacional ou dados reais. Não houve alteração financeira no servidor, migration ou deploy.

## Etapa 04 — orientação das pastas

Causa: regra global com três colunas mínimas de 220 px, 160 px e texto dentro do novo painel de meia largura. Medição anterior em Edge headless a 1440 px: área do texto com 78 px de largura e 144 px de altura, ao lado dos controles. Correção local ao módulo: duas colunas flexíveis e texto em linha inteira; 486 px de largura/24 px de altura. Em 390 px mantém uma coluna e texto dentro do painel, sem rolagem horizontal. Não mudou seleção, payload ou modo de organização.

## Etapa 05 — nome longo e Vincular

Fixture: `CAROLINA DOS SANTOS FERNANDES DA SILVA`, telefone sintético. Antes, o grupo de ações encolhia e separava Vincular/Editar em linhas diferentes no desktop; no celular a largura do botão excedia a do grupo. Depois, o nome quebra e o grupo não encolhe: ambos os botões na mesma linha, dentro do card, em 1440 e 390 px. No celular o grupo inteiro passa para a linha seguinte. Nenhum comportamento de vínculo/edição mudou.

Prova visual das duas etapas: aplicação real no Next dev local `127.0.0.1:3057`, APIs interceptadas com fixtures e service worker bloqueado, screenshots/medidas antes/depois fora do Git em `C:\codex-data\temp\pyp-hotfix-admin-qa-20261206`. As capturas foram inspecionadas; não representam sessão de produção. A fixture precisou incluir `/api/auth/destination` para o SessionBoundary atual; a ausência inicial era problema do ensaio, sem alteração na autenticação do produto. Prévia local encerrada ao terminar.

## Pacotes de crédito — preço em moeda

Reutiliza formatação/parser existente, exibe preço sem unidade de centavos no campo, converte somente ao construir `price_cents`. Reaproveitados os testes de criação/edição, parametrizando exemplos e inválidos, sem duplicar suíte. Antes da correção, os nove cenários falharam porque o campo decimal ainda não existia; depois `npm test -- app/admin/credits/page.test.tsx --reporter=dot` passou os **15 testes**. Prova payloads 100/200/1050, opcional `null`, preservação de 1050 na edição e recusa de zero/negativo/texto/casas excedentes. Reautenticação, request_id e ISO preservados.

## WhatsApp — texto solicitado

Substituição literal da orientação fornecida pelo proprietário, incluindo sua grafia. Nenhuma função ou contrato de armazenamento alterado. Conferido diff; sem novo teste que espelhe somente o texto.

## Verificações finais

- ESLint dirigido aos três arquivos TypeScript alterados: exit 0, sem avisos.
- `npx tsc --noEmit`: exit 0.
- `openspec validate fix-admin-editor-layout-and-credit-price --strict` e `git diff --check`: aprovados.
- `npm run build`: exit 0, compilação, TypeScript e geração de páginas concluídos. Nenhuma bateria adicional/backend executada.
- Manutenção: reaproveitado parser monetário e limitado CSS ao módulo do editor. Sem remoções/refatorações fora do escopo. Revisão de diff inclui exclusão de arquivo gerado `next-env.d.ts` do pacote final; sua mudança transitória veio do Next dev.
