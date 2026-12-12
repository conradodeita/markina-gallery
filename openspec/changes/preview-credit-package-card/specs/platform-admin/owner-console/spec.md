# Spec Delta

## ADDED Requirements

### Requirement: Prévia de pacote de créditos antes da gravação

O formulário de criação e edição de pacotes no Console do Proprietário SHALL mostrar uma prévia atualizada a partir do rascunho, usando o mesmo cartão oferecido aos tenants. A prévia SHALL oferecer as paletas e os modos existentes sem persistir preferências e MUST NOT iniciar compra, enviar alterações ou publicar um pacote.

#### Scenario: O proprietário altera os campos do pacote

- **WHEN** o proprietário altera textos, ícones, selo, quantidade ou valor no formulário
- **THEN** a prévia reflete os valores editados antes da confirmação do proprietário

#### Scenario: O proprietário simula a aparência

- **WHEN** o proprietário escolhe uma paleta ou modo de aparência na prévia
- **THEN** o cartão usa os tokens dessa combinação e a preferência do painel e dos tenants permanece inalterada

#### Scenario: O proprietário verifica uma oferta inativa em tela estreita

- **WHEN** o proprietário edita um pacote inativo em uma tela estreita
- **THEN** a prévia mostra o cartão abaixo dos campos, identifica a oferta como oculta do catálogo e exibe a ação de compra apenas para demonstração
