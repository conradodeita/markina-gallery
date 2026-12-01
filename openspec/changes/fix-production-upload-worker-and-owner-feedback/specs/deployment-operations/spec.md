## ADDED Requirements

### Requirement: Recuperação individual do consumidor de derivados

O worker de derivados SHALL retomar o consumo durável após encerramento inesperado, sem depender de novo upload ou reinício de outros serviços. A recuperação operacional MUST preservar imagem, ambiente, volumes e rede existentes e MUST NOT iniciar migrations.

#### Scenario: Falha transitória encerra o worker

- **WHEN** uma falha de banco encerra o consumidor em produção
- **THEN** sua política operacional permite reinício e o consumo da fila existente retoma sem criar cópias das fotos

#### Scenario: Recuperação pontual autorizada

- **WHEN** o operador recupera o worker parado
- **THEN** registra configuração anterior, imagem, resultado, impacto e rollback e preserva serviços de terceiros
