# Spec Delta

## ADDED Requirements

### Requirement: Publicação protegida do editor de créditos sobre a revisão 0137

O publicador SHALL operar sobre `20261211_0137` e validar os SHAs de produto e suporte, as imagens, o inventário e a autorização da execução. A troca SHALL abranger apenas API e frontend, sem DDL, e conservar o schema, os dados, a configuração e os serviços fora da troca.

#### Scenario: Ativação compatível por etapas

- **WHEN** o inventário, a autorização e os candidatos conferem e a prova sintética do editor, do catálogo e da compra passou
- **THEN** o executor ativa e verifica a API compatível antes de ativar o frontend
- **AND** confirma o schema, a saúde, as identidades ativas e a preservação dos outros serviços

#### Scenario: Divergência ou falha parcial

- **WHEN** o estado observado diverge antes da troca ou uma etapa falha após iniciar a troca
- **THEN** o executor recusa a etapa seguinte, registra o estado observado e mantém as referências necessárias para recuperação autorizada

#### Scenario: Recuperação com novos ícones gravados

- **WHEN** a recuperação é solicitada após a exposição da grade
- **THEN** a recuperação SHALL preservar os benefícios, seus identificadores e uma API compatível com os dados persistidos
- **AND** se a compatibilidade não for demonstrada, o executor recusa a restauração da API anterior
