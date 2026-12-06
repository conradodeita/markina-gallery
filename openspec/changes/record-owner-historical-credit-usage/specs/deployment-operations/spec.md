## ADDED Requirements

### Requirement: Publicação protegida da carteira no schema 0134

A publicação da carteira finita SHALL trocar somente API e web, preservando schema 20261204_0134 e os vínculos dos demais serviços. A operação SHALL vincular revisão integrada, imagens ARM64, runtime de origem e prova de backup recuperável a um fingerprint aprovado. A publicação de código e a conversão dos dados SHALL exigir autorizações distintas.

#### Scenario: Publicação de código com origem 0134 validada

- **WHEN** o candidato, a origem, o backup e a janela correspondem às evidências aprovadas
- **THEN** somente API e web podem ser substituídos, preservando os originais para recuperação
- **AND** o recibo confere schema, serviços retidos, saúde HTTP e carteira ainda no modo anterior

#### Scenario: Divergência de origem ou de escopo

- **WHEN** o schema, a revisão, o fingerprint, o modelo de serviço ou a identidade de backup diverge
- **THEN** a publicação é recusada antes de transferir o artefato ou interromper um serviço

#### Scenario: Candidato conjunto em revisão anterior ao executor

- **WHEN** o SHA do pacote é ancestral da revisão atual de suporte e coincide com o plano aprovado e com os rótulos das imagens
- **THEN** o estágio e o executor SHALL gerar o mesmo modelo de API, com `APP_VERSION` definido pelo SHA do pacote

#### Scenario: Conversão solicitada após publicação

- **WHEN** a reversão da aplicação já foi ensaiada e o operador solicita a conversão da carteira
- **THEN** o executor exige novo inventário da carteira, comprovação das guardas transacionais e aprovação própria

### Requirement: Restore de ensaio vinculado ao snapshot autorizado

Quando um restore protegido informar um ID de snapshot aprovado, a operação SHALL conferir o ID completo do snapshot mais recente e validado sob a trava operacional, antes de ler o dump. A execução SHALL recusar divergências sem abrir outro dump. Chamadas existentes sem seletor mantêm o contrato vigente.

#### Scenario: Outro snapshot aparece durante a revisão humana

- **WHEN** o ID mais recente no início da execução difere do ID completo aprovado no despacho
- **THEN** o restore recusa a seleção antes da leitura do dump
- **AND** o cleanup continua limitado ao ambiente temporário da própria tentativa
