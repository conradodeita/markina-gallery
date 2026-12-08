## ADDED Requirements

### Requirement: Confirmações de consumo durante o envio

A área de envio SHALL refletir consumos confirmados pelo servidor nos totais da carteira e MUST NOT criar uma linha de confirmação de débito por foto. Detalhes de arquivos com reserva, falha ou confirmação pendente SHALL continuar disponíveis.

#### Scenario: Lote com créditos confirmados e arquivos que precisam de atenção

- **WHEN** o servidor atualiza a carteira após confirmar parte das fotos de um lote
- **THEN** a interface mostra o saldo atualizado e mantém os detalhes por arquivo das reservas, falhas e pendências
- **AND** a área de envio não lista cada confirmação bem-sucedida de crédito.
