## ADDED Requirements

### Requirement: Publicação isolada do worker de ajuste de prévias no schema 0135

A publicação SHALL validar uma imagem ARM64 dedicada com RawTherapee 5.13, exigir inventário e aprovação protegida e substituir somente o worker de ajuste. O fluxo SHALL conservar os serviços produtores, a configuração das pastas, o schema e os dados. A recuperação SHALL validar o journal e a identidade do consumidor original e candidato.

#### Scenario: Recuperação do executável no worker de ajuste

- **WHEN** o proprietário aprova a imagem e o inventário da publicação
- **THEN** o fluxo encerra graciosamente o consumidor original, mantém esse contêiner para recuperação e verifica o executável e a saúde da imagem dedicada
- **AND** a API, a web, o reconhecimento facial e os demais serviços seguem ativos sob a configuração inventariada.
