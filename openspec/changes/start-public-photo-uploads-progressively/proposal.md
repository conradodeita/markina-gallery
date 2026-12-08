## Why

Um lote de 1.019 JPEGs em uma pasta pública permanecia em “Enviando foto 0 de 1019”, enquanto o servidor recebia consultas e nenhum cadastro de foto. A interface lia e calculava o SHA-256 de toda a seleção antes de iniciar qualquer transferência e repetia o cálculo para formar a chave de cada envio. Em um teste menor, oito cadastros chegaram à API e os oito envios receberam HTTP 422. A inspeção de metadados do cartão encontrou 1.019 arquivos com extensão JPG e estrutura MPO de uma foto JPEG principal de 6000 × 4000 e uma miniatura interna.

## What Changes

- Iniciar o envio de cada JPEG inédito após a conferência individual, mesmo quando ainda houver arquivos por conferir.
- Mostrar no cartão da pasta quando o navegador está preparando, conferindo ou enviando arquivos.
- Reter as repetições para uma confirmação única com quantidade e possível custo. Cancelar descarta somente os arquivos repetidos.
- Aceitar JPEGs de conteúdo com a estrutura MPO formada por uma foto principal e miniaturas auxiliares, usando a imagem principal para processamento e prévias.

## Capabilities

### Modified Capabilities

- `gallery-sales/operational-gallery-interface` recebe o contrato de progresso e início do envio na etapa Imagens para pastas públicas.
- `media-storage` aceita JPEGs de câmera que contêm uma foto primária e somente miniaturas no índice MPF.

## Impact

A mudança afeta o editor web, a validação de fonte JPEG na API e a admissão e leitura de fonte em alta resolução. Ela reaproveita o cadastro e a transferência de JPEG, os contratos da carteira, a proteção contra concorrência e o fechamento de lotes de notificação das pastas restritas. A confirmação reaproveita a mensagem compartilhada com texto compatível com a carteira finita do proprietário. A manutenção no trecho afetado reaproveita o hash já calculado e concentra a lógica compartilhada de transferência.
