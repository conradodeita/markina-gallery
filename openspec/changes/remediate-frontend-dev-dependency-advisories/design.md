# Design

## Context

See `proposal.md` for the advisory inventory and motivation. The affected package nodes are marked `dev: true` in `frontend/package-lock.json`; the production dependency tree is outside this change. The npm audit and GitHub Dependabot APIs use different grouping, so their counts must remain separate.

## Goals / Non-Goals

**Goals**

- Remove the identified advisories where a compatible patched release exists.
- Preserve reproducible npm lockfile installation and current direct production dependency versions; validate any shared transitive package update.
- Use only the selected clean worktree and keep the final diff limited to this change.

**Non-Goals**

- Change SaaS behavior, direct runtime dependencies, the Next.js application, CI policy, server configuration, or production images.
- Add npm overrides that cross a consumer's declared semver range or use `npm audit fix --force`.
- Claim deployment or production validation.

## Decisions

1. **Atualizar a árvore pelo npm sem scripts nem resolução forçada.** Atualizar apenas os pacotes nomeados nesta change e os transitivos que suas faixas já permitem. Não usar uma atualização global. `package.json` permanece igual quando as faixas atuais forem suficientes; qualquer necessidade real de alterar uma faixa direta deve ficar evidente no diff e ser justificada.
2. **Corrigir o caso major pelo consumidor compatível.** `typescript-eslint` 8.67.0 mantém os pacotes `@typescript-eslint/*` em versões exatas 8.67.0, e `@typescript-eslint/typescript-estree` declara `minimatch` `^10.2.2`. A consulta ao registry em 29/11/2026 encontrou `typescript-eslint` 8.74.0, compatível com a faixa `^8.56.0` de `eslint-config-next` 16.4.2; seu pacote `@typescript-eslint/typescript-estree` declara `minimatch` `^11.0.1`. Atualizar a família dentro da linha 8.x permite o major corrigido sem override incompatível.
3. **Manter proveniência e escopo visíveis.** Registrar separadamente o resultado de `npm audit --package-lock-only` e a lista de alertas do GitHub; o primeiro agrupou 12 vulnerabilidades (3 altas, 9 moderadas), enquanto a API do GitHub devolveu 14 alertas (5 altos, 8 moderados, 1 baixo). Registrar o alerta alto de `zod` visto no npm audit mesmo quando não estiver presente na resposta de alertas do GitHub.
4. **Aceitar apenas transitivos compartilhados necessários.** Vite/PostCSS usa as faixas `^3.3.20` para `nanoid` e `^1.2.4` para `source-map-js`; o resolvedor deduplicou essas versões também sob PostCSS runtime, elevando `nanoid` 3.3.18 → 3.3.20 e `source-map-js` 1.2.2 → 1.2.4. As versões novas continuam nas faixas de PostCSS runtime, e `npm audit --omit=dev` e o build devem passar. Nenhum outro nó runtime será alterado sem justificativa no diff.
5. **Validar sem atribuir resultados à CI antes dela existir.** Conferir consistência com `npm ci`, auditorias completa e de produção, lint, typecheck, testes frontend e build aplicável. Evidência local e futura CI devem ser registradas separadamente.

## Risks / Trade-offs

- [Atualização transitiva pode mudar mais nós que o previsto] → limitar os pacotes alvo, revisar todo o diff e reverter a task localmente se surgirem mudanças não relacionadas.
- [Pacotes deduplicados também atendem PostCSS runtime] → manter apenas `nanoid` e `source-map-js` nas versões necessárias às faixas atuais, registrar a proveniência e exigir auditoria runtime e build.
- [O major do `minimatch` pode expor incompatibilidade em ferramentas ESLint] → atualizar por uma versão compatível do consumidor `@typescript-eslint` dentro de 8.x e executar lint, typecheck e testes.
- [Divergência entre npm audit e GitHub alerts pode deixar a impressão de contagem inconsistente] → preservar fonte, data, contagem e detalhes de cada ferramenta sem somar os resultados.
- [Esta mudança não comprova segurança operacional da aplicação publicada] → limitar as conclusões ao lockfile e às ferramentas de desenvolvimento; nenhum deploy está autorizado por esta change.

## Migration Plan

Não há migration de dados nem mudança de configuração do servidor. A atualização pode ser revertida restaurando `frontend/package-lock.json` pelo PR antes da integração; após integração, usar uma reversão task-scoped se a validação revelar regressão. Nenhuma atualização remota é prevista.
