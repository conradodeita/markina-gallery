# Proposal

## Why

A candidata Stitch/Aparência foi integrada à B1 publicada e aprovada no CI #1687, mas sua migration aditiva 0134 não cabe nos canais atuais: API/web fixa 0126 e a publicação B1 encerrada fixa 0133. É necessário preparar um caminho protegido específico, sem reabrir a B1 nem relaxar suas travas.

## What Changes

- Preparar publicação pós-B1 vinculada a SHA revisado em main, CI correspondente, imagens por digest, inventário read-only e aprovação operacional explícita.
- Permitir exclusivamente a transição 0133 → 0134 de Aparência, com recusa de schema, cadeia, imagem ou inventário divergentes e verificação antes de iniciar binários novos.
- Reutilizar identificação, locking, proveniência Compose, preservação de originais e evidências dos componentes de release existentes; não criar outra engine de publicação.
- Preservar mídia, ledger, segredos, configurações, filas e serviços de outros projetos; manter scheduler e dispatch seletivo no estado inventariado.
- Separar o aceite visual autenticado da UI, o ensaio seletivo 3.7c e a conversão/abertura histórica da carteira do proprietário. Esses últimos não são efeitos implícitos da publicação.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `deployment-operations`: contrato de publicação protegida da UI sobre uma B1 já publicada, com migration aditiva delimitada e recuperação de aplicação sem restauração automática do banco ativo.

## Impact

Afeta a preparação de artefatos, gates e workflow manual do release pós-B1, adaptadores operacionais e testes sintéticos. A interface alvo continua na PR #508, SHA inicial `6fbdc4a7b265c275833c96500641538e15fb8ba8`; alterações de UI após feedback exigirão CI do novo SHA. O estado da implementação e suas evidências constam em validation.md; esta proposta não autoriza execução remota ou deploy. Preservar as fontes e os três arquivos locais de fechamento B1.
