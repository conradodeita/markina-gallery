# Modified Specification: Tenant Foundation

## ADDED Requirements

### Requirement: Exposição pública mínima da aparência do tenant

O contrato público de uma galeria SHALL expor somente o identificador allowlisted de paleta necessário à apresentação visual, vinculado ao tenant dono da galeria já autorizada. Essa resposta SHALL NOT expor outras configurações ou dados privados do tenant.

#### Scenario: Galeria pública carrega sua paleta

- **WHEN** cliente abre uma galeria pública válida
- **THEN** o frontend recebe e aplica somente a paleta aprovada do tenant proprietário daquela galeria

#### Scenario: Falha ou paleta inválida

- **WHEN** a configuração não está disponível ou não pertence ao tenant da galeria
- **THEN** a resposta usa `neutral` sem revelar configurações adicionais ou consultar tenants não relacionados
