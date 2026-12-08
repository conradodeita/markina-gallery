## ADDED Requirements

### Requirement: Publicação coordenada no schema vigente

O perfil SHALL publicar este hotfix protegido no schema 0135, com candidatos ARM64 vinculados à revisão e ao inventário aprovados. O indexador compatível MUST estar verificado antes da nova API.

#### Scenario: Publicação sem expansão de schema

- **WHEN** CI, artefatos, inventário e autorização protegida estiverem verificados
- **THEN** o executor atualiza somente o indexador, API e web, preserva as imagens e containers anteriores e verifica o schema existente e a saúde dos serviços

#### Scenario: Recuperação após admissão MPO

- **WHEN** houver rollback após a API aceitar MPO
- **THEN** o executor restaura a API anterior antes de retirar o indexador compatível e preserva as fontes já recebidas no fluxo existente
