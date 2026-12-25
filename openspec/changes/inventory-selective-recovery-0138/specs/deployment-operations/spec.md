## ADDED Requirements

### Requirement: Inventário protegido da recuperação seletiva 0138
O canal de inventário SHALL vincular as imagens ARM64 do candidato aprovado ao runtime observado, usando apenas metadados do Docker e rotas HTTPS públicas predefinidas.

#### Scenario: Estado apto ao inventário
- **WHEN** o workflow manual integrado tem CI verde e aprovação do ambiente
- **AND** as imagens exatas estão presentes e a configuração pública de cadastro retorna HTTP 404
- **THEN** o inventário SHALL emitir fingerprint e evidência sanitizada.

#### Scenario: Estado divergente
- **WHEN** o candidato, a saúde observável ou a condição de cadastro fechado diverge
- **THEN** o inventário SHALL recusar emitir fingerprint.
