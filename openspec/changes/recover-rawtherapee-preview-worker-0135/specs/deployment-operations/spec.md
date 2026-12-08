## ADDED Requirements

### Requirement: Recuperação do worker de ajuste com RawTherapee

O worker de ajuste automático SHALL executar uma imagem ARM64 dedicada e validada para renderização com RawTherapee 5.13. A recuperação da imagem no schema `20261207_0135` SHALL ser limitada a esse serviço, preservar a configuração do runtime e permitir restaurar o consumidor anterior.

#### Scenario: Validação sintética do candidato dedicado

- **WHEN** o procedimento prepara a imagem do consumidor de ajustes
- **THEN** identifica a revisão e o ID da imagem ARM64 e comprova, sem dados de clientes, que a CLI pode gerar a prévia com as dimensões esperadas.

#### Scenario: Retomada dos ajustes de uma pasta

- **WHEN** o consumidor dedicado passa as verificações e o administrador solicita reexecução para a pasta afetada
- **THEN** o processamento reutiliza as prévias convencionais para regenerar os resultados pendentes e a fonte temporária volta a seguir os critérios vigentes de limpeza, preservando os débitos já confirmados.
