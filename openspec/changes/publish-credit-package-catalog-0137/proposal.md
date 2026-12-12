# Proposal

## Why

O catálogo de créditos foi integrado no PR #547 e a CI do commit `1d7fa4710de1e44070e809e8e5df1065f01545c8` passou. Sua publicação requer a expansão 0137, enquanto o publicador existente para a 0136 está vinculado ao produto anterior.

## What Changes

- Preparar um fluxo manual protegido para publicar a expansão 0136 → 0137 e trocar API e web da Markina.
- Submeter à revisão a manutenção dos demais serviços em execução durante a expansão, condicionada à prova de compatibilidade e à aprovação específica.
- Vincular os candidatos, o inventário, o backup, a publicação e eventual recuperação ao SHA revisado e ao ambiente protegido.

## Capabilities

### Modified Capabilities

- `deployment-operations` recebe o contrato operacional específico para a expansão 0137.

## Impact

A proposta abrange scripts e testes operacionais. A publicação, a migração de produção e a recuperação exigem revisão e autorizações próprias.
