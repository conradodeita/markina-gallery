# Spec Delta

## ADDED Requirements

### Requirement: Controle global do cadastro de tenants pelo proprietário

Somente o `PlatformOwner` ativo e autenticado SHALL consultar e alterar a configuração global de ingresso público de fotógrafos. **Configurações** SHALL exibir, no card **Funcionalidades**, o checkbox **Permitir cadastro de novos tenants**, a disponibilidade efetiva e uma confirmação explícita de salvamento.

#### Scenario: Instalação atualizada

- **WHEN** a configuração é consultada pela primeira vez após a atualização
- **THEN** o proprietário vê o checkbox desmarcado e o portal fechado

#### Scenario: Ator sem permissão

- **WHEN** visitante, fotógrafo sem propriedade global ou operador técnico sem propriedade tenta ler ou alterar a configuração
- **THEN** o controle fica oculto na interface, a API nega o acesso e a configuração é preservada

#### Scenario: Salvamento confirmado pelo proprietário

- **WHEN** o proprietário autorizado salva um valor diferente com senha e TOTP válidos e as condições para a mudança estão satisfeitas
- **THEN** o valor é confirmado após commit, persiste entre sessões e reinícios e há um único evento por alteração efetiva

#### Scenario: Abertura operacional indisponível

- **WHEN** falta autorização ou configuração válida de produção
- **THEN** o proprietário vê o impedimento sem exposição de segredos, a abertura é recusada e o fechamento segue disponível

### Requirement: Escrita auditada da disponibilidade global de cadastro

A alteração da configuração global de cadastro SHALL validar a origem, exigir senha atual e TOTP do proprietário e revalidar a autorização antes do commit. O estado e a auditoria SHALL ser gravados na mesma transação. O evento SHALL registrar ator, instante UTC e valor alterado, sem credenciais ou dados de candidatos.

#### Scenario: Escrita recusada ou falha ao gravar auditoria

- **WHEN** a origem, sessão ou reautenticação falha ou a transação não consegue persistir a auditoria
- **THEN** o estado persistido é preservado e a interface não mostra uma confirmação de salvamento
