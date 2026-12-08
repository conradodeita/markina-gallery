## ADDED Requirements

### Requirement: JPEG de conteúdo com miniaturas embutidas no padrão MPF

O upload autenticado de JPEG de conteúdo do fotógrafo SHALL aceitar um arquivo interpretado como MPO quando o índice MPF declarar uma imagem JPEG principal seguida somente de miniaturas auxiliares. A validação SHALL decodificar a imagem principal antes de armazenar o arquivo. O sistema SHALL criar uma única foto, preservar os bytes recebidos sob a política de armazenamento privado existente e usar somente a imagem principal para análise e geração de derivados.

#### Scenario: Foto de câmera com miniatura embutida

- **WHEN** o fotógrafo envia um JPEG de conteúdo com uma foto principal e miniatura embutida, dentro dos limites da rota
- **THEN** o sistema aceita o mesmo arquivo sob o SHA-256 do envio, gera derivados JPEG a partir da foto principal e aplica o limite de resolução e a política de descarte existentes
- **AND** uma carteira finita consome um crédito somente após o armazenamento durável, inclusive se o envio for repetido tecnicamente

#### Scenario: Arquivo fora do contrato

- **WHEN** o upload contém vários quadros de foto em vez de miniaturas auxiliares, a imagem primária é inválida ou os bytes estão em formato não permitido
- **THEN** a API recusa o envio, não cria derivados e libera qualquer reserva após provar que a fonte não foi armazenada
