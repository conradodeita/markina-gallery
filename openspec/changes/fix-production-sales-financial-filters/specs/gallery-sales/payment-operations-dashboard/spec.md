## ADDED Requirements

### Requirement: Consulta explícita de seleções em aberto
O painel SHALL oferecer “Seleções em aberto” na situação financeira e retornar somente seleções atuais sem pedido, preservando os critérios de cliente, galeria, período e tenant. A opção SHALL limpar e desabilitar provedor/meio, pois nenhuma origem financeira foi escolhida. Todos e pendências prioritárias SHALL preservar seus contratos existentes.

#### Scenario: Consultar seleção antes da compra
- **WHEN** o fotógrafo aplica Seleções em aberto
- **THEN** a listagem exibe os carrinhos elegíveis e nenhum pedido, sem modificar seleções ou criar venda

#### Scenario: Seleção com origem incompatível na API
- **WHEN** uma consulta combina Seleções em aberto com provedor ou meio de pagamento
- **THEN** nenhum carrinho é atribuído a esse provedor ou meio e a consulta retorna vazia

### Requirement: Filtros por origem e meio financeiro
O painel SHALL distinguir PIX do sistema, Mercado Pago — PIX e Mercado Pago — cartão de crédito. O filtro SHALL combinar provedor e meio com situação, cliente, galeria e período usando a projeção financeira efetiva, preservando Mercado Pago agregado e histórico InfinitePay. Consultas sem meio SHALL manter compatibilidade.

#### Scenario: Mesmo estado em meios diferentes
- **WHEN** o fotógrafo filtra Mercado Pago — PIX e Aguardando pagamento
- **THEN** somente pedidos Mercado Pago PIX nesse estado aparecem, excluindo PIX do sistema e cartão

#### Scenario: Trocar para cartão ou PIX do sistema
- **WHEN** o fotógrafo troca o meio e reaplica os filtros
- **THEN** os critérios anteriores de meio são substituídos e nenhum resultado de outra origem é misturado

### Requirement: CSV respeita origem e meio
Os dois formatos de CSV SHALL aplicar os mesmos critérios de provedor, meio e situação da listagem. Seleções em aberto SHALL retornar ausência de pedidos para exportação, sem converter seleção em receita. Autenticação, isolamento e formato existentes SHALL permanecer.

#### Scenario: Exportar pedidos do meio escolhido
- **WHEN** o fotógrafo exporta uma consulta Mercado Pago cartão
- **THEN** o CSV inclui todos os pedidos autorizados desse meio nos critérios aplicados, sem limite do cursor

#### Scenario: Exportar seleção sem pedido
- **WHEN** o fotógrafo exporta Seleções em aberto
- **THEN** a API retorna 204 e a interface informa ausência de pedidos para exportar
