## ADDED Requirements

### Requirement: Cabeçalho compacto do portal autenticado

O portal da cliente SHALL reunir logotipo, escolha de tema, perfil, notificações do dispositivo e saída no cabeçalho responsivo. O perfil SHALL mostrar «Logado como» ao abrir. Os controles por ícone SHALL ter nomes acessíveis.

#### Scenario: Navegação em tela estreita
- **WHEN** a cliente acessa biblioteca ou galeria autenticada no celular
- **THEN** ela pode abrir o perfil e acessar os controles de cabeçalho sem rolagem horizontal
- **AND** os links Galerias, Carrinho e Compras exibem texto e ícone mantendo os destinos e a quantidade de itens do carrinho

#### Scenario: Notificações do dispositivo
- **WHEN** a cliente aciona o sino em um navegador elegível
- **THEN** o controle usa o fluxo existente de consentimento ou desativação
- **AND** o sino só aparece em verde quando a inscrição está efetivamente ativa
