# Proposal

## Why

O piloto inclui runtime e schema que excedem o escopo aprovado do release API/web. A preparação deve produzir um candidato verificável e passível de revisão protegida antes de qualquer operação no host.

## What Changes

- Empacotar API, frontend, worker, configuração Nginx e a migration 0139 no mesmo candidato.
- Registrar a aprovação protegida vinculada ao SHA, ao pacote e ao inventário revisado.

## Capabilities

### New Capabilities

### Modified Capabilities

- `deployment-operations` — preparar e aprovar o pacote do piloto com verificação de proveniência.

## Impact

GitHub Actions, Dockerfiles existentes e artefatos privados do CI. A execução no host exige um operador específico aprovado após o inventário real.
