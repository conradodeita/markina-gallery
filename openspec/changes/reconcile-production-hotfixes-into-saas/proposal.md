## Why
Os hotfixes operacionais de upload e filtros financeiros estão preservados em branches antigas, mas não na main SaaS. O proprietário autorizou em01/12 sua integração local para impedir regressão na próxima publicação.
## What Changes
- Portar somente comportamento/regressões de upload, locks e filtros à main39c32662, preservando os contratos SaaS e backup.
- Registrar a proveniência dos patches que só existiam nas imagens/patchers antigos; não executar os patchers nem copiar imagens.
- Validar concorrência, feedback e consultas por Tenant em testes locais/CI. Preparar PR sem deploy ou merge automático.
## Capabilities
### New Capabilities
Nenhuma.
### Modified Capabilities
- `media-storage/protected-previews`: fluxo de upload/locks e contagem confirmada já especificados no hotfix.
- `gallery-sales/payment-operations-dashboard`: filtros por seleção e meio já especificados no hotfix.
## Impact
API/worker/frontend/testes/Compose próprios. Sem migration, dependências, credenciais ou operações de produção. Arquivos operacionais de hotfix, snapshots e operadores de rollback não entram na nova implementação. Artefatos originais das duas changes permanecem como evidência histórica, sem declarar tarefas de produção feitas por esta coordenação.
