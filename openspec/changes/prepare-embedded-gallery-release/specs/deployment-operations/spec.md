# Spec Delta

## ADDED Requirements

### Requirement: Preparação protegida do release de autenticação incorporada

O pipeline SHALL gerar um pacote de SHA único com API, frontend, worker, Nginx e migration de 0138 para 0139. A aprovação SHALL referenciar pacote íntegro, CI verde do SHA da main e fingerprint do inventário revisado antes de qualquer promoção.

#### Scenario: Preparação offline

- **WHEN** o operador solicita a preparação de um candidato
- **THEN** o pipeline gera as imagens e valida Nginx e o SQL da migration em runner descartável, sem acesso ao destino

#### Scenario: Aprovação de pacote exato

- **WHEN** o operador solicita aprovação com um pacote da main e a evidência correspondente
- **THEN** o ambiente protegido confere SHA, CI, proveniência e hashes e gera um recibo
- **AND** divergência impede o recibo e a aprovação não promove o pacote
