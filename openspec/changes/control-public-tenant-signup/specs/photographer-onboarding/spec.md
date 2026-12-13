# Spec Delta

## ADDED Requirements

### Requirement: Disponibilidade do cadastro público de fotógrafos em produção

O cadastro público SHALL abrir somente no domínio canônico aprovado, quando autorizado para produção, com configuração válida de Turnstile, canal de envio OTP/SMTP, retenção e recuperação de acesso, e com o controle global marcado pelo proprietário. O backend MUST preservar validação anti-bot, maioridade declarada, limites, verificação de e-mail, senha e isolamento do provisionamento. Em ambiente de desenvolvimento ou teste, a prova local SHALL conservar seu gate e seus transportes sintéticos.

#### Scenario: Portal fechado

- **WHEN** a configuração global está ausente ou desmarcada, a preparação operacional está incompleta, o domínio não é autorizado ou ocorre falha na leitura da configuração
- **THEN** a API mantém resposta pública sanitizada, não entrega configuração utilizável e não cria candidatura, enfileira novo OTP ou provisiona tenant

#### Scenario: Endereço do proprietário depende do fallback de instalação

- **WHEN** o tenant do proprietário não tem endereço canônico ativo e explícito
- **THEN** o controle de abertura SHALL informar a pendência e a API MUST manter o cadastro fechado para preservar o acesso às galerias existentes

#### Scenario: Abertura autorizada

- **WHEN** o portal está aberto e o candidato passa por anti-bot, verificação de e-mail e senha válidos
- **THEN** o provisionamento existente cria uma única conta exploratória e um tenant isolado com carteira finita sem saldo inicial

#### Scenario: Fechamento com cadastro pendente ou concorrente

- **WHEN** o proprietário confirma o fechamento
- **THEN** escrituras de início, verificação e conclusão do cadastro não passam pelo bloqueio após o fechamento confirmado
- **AND** candidaturas já persistidas permanecem sujeitas ao cancelamento protegido e aos prazos originais de uso e retenção, inclusive se houver nova abertura
- **AND** tenants confirmados antes do fechamento mantêm seus acessos e dados

#### Scenario: Recuperação de conta com o cadastro fechado

- **WHEN** a recuperação por e-mail está autorizada e configurada em produção e o cadastro está fechado
- **THEN** contas elegíveis criadas pelo website mantêm a recuperação aprovada com verificação de origem, resposta neutra e fatores existentes
- **AND** a recuperação não cria candidatura, tenant ou sessão
