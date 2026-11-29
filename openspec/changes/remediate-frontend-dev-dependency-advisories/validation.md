# Resultados de validação

## Ambiente

- Data: 29/11/2026.
- Worktree local: `D:\pyp-frontend-dev-deps-20261129`, branch `codex/remediate-frontend-dev-deps-20261129`, baseada no `main` observado em `ad2e7ec171657862b6293be5260c912c47a5c815`.
- Node.js `v24.15.0`; npm `11.12.1`.
- Instalação e build ocorreram em D:, sem alterações de servidor, banco, credenciais ou dados reais.

## Task 3.1 — instalação e auditorias

- `npm ci --cache D:\pyp-frontend-dev-deps-20261129\.npm-cache --no-audit --no-fund`: código 0; 444 pacotes instalados.
- `npm audit`: código 0; 0 informativas, baixas, moderadas, altas, críticas ou totais.
- `npm audit --omit=dev`: código 0; 0 vulnerabilidades runtime.
- A consulta GitHub/Dependabot de 29/11/2026 ao `main` reportou separadamente 14 alertas (5 altos, 8 moderados e 1 baixo). Esse retrato remoto ainda corresponde ao `main`; a alteração desta worktree não foi enviada e não se afirma que os alertas remotos já foram fechados.
- `npm ci` reportou que `eslint@9.39.5` está fora do suporte upstream. O aviso não corresponde a uma vulnerabilidade do audit e não foi ampliada a atualização de escopo.

## Task 3.2 — validações frontend

- `npm run lint`: código 0, 0 erros e 38 avisos em arquivos-fonte não modificados nesta change.
- `npx --no-install tsc --noEmit`: código 0.
- `npm run build`: código 0 com Next.js 16.4.5; compilação, TypeScript, coleta de dados e geração das 27 páginas estáticas concluídas.
- Primeira execução `npm test`: 732/734 passaram. Houve timeout na paginação de pastas do editor e uma consulta da árvore do monitor não completou durante a execução paralela padrão.
- Reexecução direcionada de cada teste falho: ambos passaram isoladamente.
- Reexecução completa `npm test -- --maxWorkers=2`: código 0; 91/91 arquivos e 734/734 testes passaram em 254,35 s. Nenhum código de produto foi modificado em resposta aos timeouts.

## Task 3.3 — diff e limites

- O lockfile alterou 55 nós: 53 nós `dev` e dois nós transitivos compartilhados com PostCSS runtime (`nanoid` 3.3.18 → 3.3.20 e `source-map-js` 1.2.2 → 1.2.4), mantidos nas faixas aceitas pelo consumidor.
- `frontend/package.json` não foi alterado. A revisão task-scoped inclui somente `frontend/package-lock.json` e esta change OpenSpec.
- `git diff --cached --check`: código 0 após stage explícito dos seis arquivos task-scoped. `openspec validate remediate-frontend-dev-dependency-advisories --strict`: válido; `skip_specs: true` foi aceito para a mudança sem comportamento de produto.
- O diff staged contém somente `frontend/package-lock.json` e os cinco artefatos desta change (`.openspec.yaml`, proposta, design, tasks e validation); `frontend/package.json` não tem diff. Os diretórios temporários de instalação/build não estão staged.
- Nenhum resultado desta validação comprova CI, merge, publicação ou comportamento em produção; o workflow somente poderá validar o commit enviado à PR.
