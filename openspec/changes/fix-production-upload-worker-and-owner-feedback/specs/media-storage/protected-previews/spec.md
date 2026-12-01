## MODIFIED Requirements

### Requirement: Derivados locais sem metadados sensíveis

O sistema SHALL gerar e armazenar miniaturas e prévias derivadas no armazenamento local autorizado, sem EXIF/GPS e sem usar Google Drive como origem de entrega.

#### Scenario: Geração de prévia

- **WHEN** uma foto é preparada para uma galeria ativa
- **THEN** o sistema produz uma prévia limitada à resolução configurada e uma miniatura sem metadados sensíveis, preservando o arquivo original fora da entrega web

#### Scenario: Reprocessamento idempotente

- **WHEN** o processamento da mesma foto é repetido
- **THEN** o sistema reutiliza ou substitui somente os derivados daquela foto sem criar cópias inconsistentes

#### Scenario: Recebimento concorrente com geração

- **WHEN** novas fotos são recebidas enquanto prévias da mesma conta são geradas
- **THEN** os dois fluxos progridem sem bloqueio recíproco entre o gate da conta e as referências de mídia, preservando operações duráveis, proteção contra encerramento concorrente e retomada sem duplicar fotos

## ADDED Requirements

### Requirement: Contagem final de upload por confirmação

O painel SHALL contar arquivos cujo envio foi confirmado pelo servidor, independentemente da posição do primeiro erro. Após percorrer um lote com falhas, SHALL informar envios confirmados e arquivos sem confirmação, sem declarar interrupção na posição de um erro anterior. A confirmação de envio MUST NOT significar processamento de prévia concluído. Falha de fechamento do lote MUST permanecer visível mesmo quando todos os arquivos foram aceitos.

#### Scenario: Erro em um arquivo seguido por envios aceitos

- **WHEN** uma foto falha e as seguintes são enviadas com sucesso
- **THEN** o resumo conta todos os envios confirmados e mantém a pendência da foto sem confirmação, sem usar o índice do primeiro erro como quantidade enviada

#### Scenario: Todos enviados e fechamento pendente

- **WHEN** todos os arquivos são aceitos mas o fechamento do lote falha
- **THEN** o resumo preserva o total confirmado e informa a pendência de fechamento, sem afirmar perda dos arquivos
