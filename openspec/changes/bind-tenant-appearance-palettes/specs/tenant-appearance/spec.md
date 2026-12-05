# Capability: Tenant Appearance

## ADDED Requirements

### Requirement: Identidade de paleta do fotógrafo

O sistema SHALL persistir uma única paleta aprovada por tenant de fotógrafo, aplicá-la ao painel e às galerias vinculadas e SHALL validar cada gravação contra a enumeração aprovada.

#### Scenario: Fotógrafo escolhe paleta

- **WHEN** fotógrafo autorizado escolhe uma das dez paletas no modal de Aparência
- **THEN** a seleção é salva para o tenant ativo e passa a identificar o painel e as galerias desse tenant, inclusive em outros dispositivos

- **AND** o controle permite ao fotógrafo alternar claro/escuro independentemente da paleta.

#### Scenario: Preferência de tenant inválida ou ausente

- **WHEN** a paleta do tenant estiver ausente, inválida ou indisponível
- **THEN** a interface usa `neutral` e não interpreta valores livres como cores CSS

### Requirement: Modo individual restrito do cliente

O cliente SHALL poder escolher somente Claro ou Escuro para a paleta definida pelo fotógrafo da galeria atual; SHALL NOT escolher outra paleta.

#### Scenario: Cliente alterna modo

- **WHEN** cliente alterna claro/escuro em galeria vinculada a um fotógrafo
- **THEN** o modo muda para aquele navegador e a paleta do fotógrafo permanece aplicada

#### Scenario: Cliente acessa fotógrafos diferentes

- **WHEN** o mesmo cliente abre galerias de dois tenants com paletas diferentes
- **THEN** cada galeria aplica a paleta do tenant ao qual está vinculada e mantém a preferência de modo claro/escuro do cliente

### Requirement: Modo claro explícito por padrão
A interface SHALL usar Claro quando não houver preferência válida explícita. O valor legado `system` SHALL NOT acompanhar a preferência do sistema operacional; somente `light` e `dark` podem determinar o modo e ser persistidos por escolha explícita.

#### Scenario: Preferência ausente ou legado `system`
- **WHEN** a chave de modo estiver ausente, inválida ou contiver o valor legado `system`, inclusive quando o dispositivo preferir Escuro
- **THEN** o bootstrap e a interface usam Claro até a pessoa escolher explicitamente Claro ou Escuro, sem apagar a chave legada

### Requirement: Contraste de paleta

Cada combinação permitida de paleta, modo e superfície SHALL manter contraste de pelo menos 4.5:1 para texto normal e 3:1 para texto grande e componentes/indicadores essenciais. Cor SHALL NOT ser o único sinal de estado.

#### Scenario: Texto e controles em todas as paletas

- **WHEN** qualquer paleta for renderizada em Claro ou Escuro
- **THEN** textos, links, foco, bordas essenciais, botões e estados de sucesso/erro permanecem perceptíveis e atendem os limites aplicáveis

### Requirement: Legibilidade de todas as superfícies textuais

Todo texto visível em superfície alterada pela paleta SHALL permanecer legível em todos os modos suportados. Controles desabilitados MUST manter a legibilidade. Pixels de fotografias SHALL NOT receber filtros de aparência.

#### Scenario: Texto auxiliar, desabilitado e sobre fotografia

- **WHEN** a interface exibe títulos, texto auxiliar, campos, estados, controles desabilitados, diálogos ou título sobre fotografia em qualquer paleta e modo
- **THEN** o texto continua legível com contraste verificável, controles desabilitados não reduzem a legibilidade por opacidade e a fotografia permanece visualmente inalterada
