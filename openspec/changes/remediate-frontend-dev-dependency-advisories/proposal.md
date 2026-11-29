# Proposal

## Why

Em 29/11/2026, a consulta autenticada de alertas do GitHub encontrou 14 avisos na árvore `frontend/package-lock.json` (5 altos, 8 moderados e 1 baixo). A auditoria npm do lockfile agrupou 12 vulnerabilidades (3 altas e 9 moderadas), incluindo avisos adicionais para ferramentas de desenvolvimento; as versões afetadas são usadas por testes, lint e ferramentas do frontend.

## What Changes

- Atualizar somente o lockfile do frontend para versões corrigidas compatíveis das dependências de desenvolvimento, respeitando ao menos estes patches: `undici` 8.12.2, `vite` 8.2.4, `@vitest/mocker` 4.1.12 e `zod` 4.6.6.
- Remover `minimatch` 10.2.6 vulnerável atualizando `typescript-eslint` de 8.67.0 para uma versão 8.x compatível que declare `@typescript-eslint/typescript-estree` com `minimatch` 11.0.1 ou superior corrigido; não forçar override incompatível.
- Registrar duas dependências transitivas compartilhadas elevadas pelo resolvedor para atender ao PostCSS do Vite: `nanoid` 3.3.18 → 3.3.20 e `source-map-js` 1.2.2 → 1.2.4. Ambas continuam dentro das faixas declaradas pelo PostCSS runtime; confirmar isso por auditoria runtime e build local.
- Manter os resultados das auditorias npm e Dependabot, a árvore de dependências, as validações frontend e a revisão do diff registrados nesta change.
- Não alterar dependências runtime diretas, funcionalidade, imagem, workflow, servidor, banco, segredo, dado real, merge ou deploy.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

Nenhuma. Esta change atualiza ferramentas e o lockfile sem alterar comportamento de produto; `.openspec.yaml` usa `skip_specs: true`.

## Impact

Altera `frontend/package-lock.json` e os artefatos desta change. Todos os nós vulneráveis identificados estão marcados como dependências de desenvolvimento no lockfile. `frontend/package.json` e as dependências runtime diretas ficam fora do escopo; duas dependências transitivas compartilhadas com PostCSS runtime sobem para patches compatíveis e serão verificadas por `npm audit --omit=dev` e build local.
