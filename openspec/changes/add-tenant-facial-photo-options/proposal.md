# Proposal

## Why

Cada fotógrafo precisa decidir quais formas de fornecer uma foto de referência oferece aos clientes. A escolha deve valer para as galerias do próprio tenant e manter a busca pelo toque em um rosto já indexado.

## What Changes

- Adicionar **Funcionalidades** em **Configurações**, com dois controles independentes para a busca facial: **Escolher foto do dispositivo** e **Tirar foto com a câmera**.
- Começar com as duas opções habilitadas, preservando a experiência atual. Mudanças em uma conta não afetam outras contas.
- Mostrar para o cliente somente as opções habilitadas. Quando ambas estiverem desligadas, mostrar no topo, no lugar da seleção de foto: “Encontre a primeira foto, em seguida clique no rosto para encontrar as demais fotos”.
- Manter o clique em um rosto indexado sob as regras atuais de autorização, disponibilidade do índice e privacidade.

## Capabilities

### New Capabilities

- `privacy-biometric/tenant-facial-photo-options`: controle por tenant dos dois caminhos de fornecimento de referência e orientação de busca por rosto sem referência enviada.

### Modified Capabilities

Nenhuma spec consolidada é substituída. A configuração complementa os contratos de upload consentido e consulta por região das changes `integrate-private-facial-filter` e `simplify-mobile-gallery-face-search`.

## Impact

Configurações administrativas, painel facial da galeria autenticada, admissão de referência pela API e persistência aditiva das duas preferências. Reutilizar a captura guiada, o seletor de arquivos, o consentimento e a busca por região existentes. A alteração substitui a exibição incondicional dos dois botões e equivale a uma preferência de produto, aplicável aos fluxos oficiais. Não há mudança de motor, trabalhadores, mídia, permissões de acesso ou integração externa.

## Non-goals

- Atestar a origem física da imagem no dispositivo, desativar a câmera no sistema operacional ou bloquear capturas de tela.
- Gerenciar as opções por galeria individual, cancelar consultas admitidas ou modificar retenção biométrica.
- Publicar em produção sem autorização operacional específica.
