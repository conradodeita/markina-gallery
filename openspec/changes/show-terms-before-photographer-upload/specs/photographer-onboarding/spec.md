# Spec Delta

## ADDED Requirements

### Requirement: Preflight de Termos antes do envio

Antes de iniciar uma operação de upload de fotógrafo SaaS, a interface SHALL consultar o estado de onboarding. Se o perfil está completo, os Termos vigentes estão disponíveis e falta aceite, SHALL abrir um diálogo acessível na mesma tela antes de registrar foto ou transferir bytes, exibindo sem truncamento o texto integral e a versão retornados pela API autenticada.

#### Scenario: Aceite pendente detectado antes do envio

- **WHEN** o status do tenant confirma ausência de aceite vigente
- **THEN** nenhum registro ou byte de foto é enviado e o fotógrafo pode ler os Termos na tela atual

### Requirement: Fallback seguro para gate de upload

Se a versão mudar entre o preflight e o servidor, o primeiro 409 de onboarding SHALL interromper a sequência atual de arquivos e mostrar o mesmo diálogo. A confirmação SHALL iniciar desmarcada, exigir ação afirmativa para a versão exibida e usar somente o endpoint de aceite existente. O documento indicado pela API como somente de teste SHALL ser identificado como sintético/local e MUST NOT liberar upload em produção.

#### Scenario: Aceite explícito e retomada manual

- **WHEN** o fotógrafo confirma a versão mostrada
- **THEN** o servidor registra o aceite, a interface informa o resultado e permanece na tela; novo upload depende de ação manual e MUST NOT ser reenviado automaticamente

#### Scenario: Gate de compra sem aceite

- **WHEN** o fotógrafo acessa a compra de créditos sem aceite vigente
- **THEN** o diálogo não aparece e a elegibilidade de compra permanece sob o contrato independente de perfil, e-mail e controles financeiros

### Requirement: Bloqueio claro por falha de status ou Termos

Perfil incompleto, documento indisponível, falha de API ou versão alterada SHALL manter o upload bloqueado e explicar a pendência, sem inventar ou aceitar texto sintético fora do modo de teste. A interface SHALL oferecer Configurações e, quando seguro, carregar explicitamente a versão atual com a confirmação desmarcada.

#### Scenario: Perfil incompleto ou API indisponível

- **WHEN** o status ou documento não comprova os pré-requisitos para aceite
- **THEN** não há registro ou upload de foto, a interface explica o bloqueio e oferece Configurações

#### Scenario: Versão mudou durante a leitura

- **WHEN** o endpoint de aceite rejeita a versão exibida como desatualizada
- **THEN** nenhum sucesso é anunciado e a interface oferece carregar o documento vigente antes de nova confirmação

### Requirement: Acessibilidade do diálogo de Termos

O diálogo SHALL ter nome acessível, foco inicial visível, navegação e fechamento por teclado, retorno do foco a controle visível e texto integral rolável em telas estreitas. Fechar sem confirmar MUST NOT registrar aceite.

#### Scenario: Uso por teclado ou dispositivo móvel

- **WHEN** o diálogo é aberto por teclado ou em tela estreita
- **THEN** foco, conteúdo, checkbox e ações continuam acessíveis sem truncamento
