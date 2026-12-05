## ADDED Requirements

### Requirement: Composição Stitch da Plataforma

A rota Plataforma SHALL usar a navegação lateral, o cabeçalho e a hierarquia responsiva Dourado Claro do redesign, identificando o contexto de administração global. O shell SHALL preservar o acesso por teclado e celular; o conteúdo do Console SHALL continuar condicionado à capability `read_console` e ficar inerte durante revalidação.

#### Scenario: Proprietário abre a Plataforma

- **WHEN** o proprietário autorizado abre `/admin/platform` no desktop ou celular
- **THEN** vê a composição nova, com acesso à busca explícita do diretório e à rota de Créditos
- **AND** uma sessão sem capability não monta os dados ou formulários do Console

### Requirement: Apresentação responsiva do diretório do proprietário

O console SHALL indicar o contexto do proprietário e apresentar busca, resultados e resumo no espaço autorizado. A consulta de contas SHALL continuar explícita. Sessões sem a capability exigida SHALL NOT montar o diretório.

#### Scenario: Proprietário consulta uma conta

- **WHEN** o proprietário aplica um filtro ou escolhe a organização e abre um resultado
- **THEN** a interface apresenta a identificação, a disponibilidade e o encerramento do resultado e os dados mínimos do resumo retornado
- **AND** vazio, indisponibilidade e revalidação continuam visíveis, sem preencher campos com valores inferidos

### Requirement: Apresentação responsiva da auditoria e do armazenamento

O console SHALL manter a auditoria sob consulta explícita e apresentar os campos retornados de cada evento. Fontes e cotas SHALL estar associadas às observações retornadas.

#### Scenario: Proprietário consulta registros operacionais

- **WHEN** o proprietário consulta auditoria ou lê os registros de armazenamento
- **THEN** o estado apresentado corresponde à resposta, incluindo ausência de registro
- **AND** uma autorização salva ou cota antiga não implica saúde atual nem execução de backup

### Requirement: Apresentação responsiva dos Termos do fotógrafo

O console SHALL distinguir edição de rascunho, publicação de versão e protocolos de aceite por conta. Os controles SHALL preservar a revisão, as confirmações, as credenciais e os estados existentes.

#### Scenario: Proprietário revisa ou publica Termos

- **WHEN** consulta o rascunho ou a lista de versões
- **THEN** vê os estados e preview autorizado, com publicação separada e protegida pelos mesmos fatores

### Requirement: Apresentação separada das operações de conta

O console SHALL distinguir liberação de endereço e disponibilidade da conta. Cada painel SHALL preservar as precondições, a confirmação existente e os fatores de sua operação.

#### Scenario: Proprietário abre uma conta com ação disponível

- **WHEN** o estado do endereço ou da conta permite uma ação
- **THEN** a interface apresenta o formulário correspondente e preserva a conferência do estado esperado

### Requirement: Apresentação dos painéis de suporte

Os painéis de TOTP e recuperação assistida SHALL separar consulta, estado retornado e ações autorizadas. Todos os campos e fatores exigidos SHALL manter as mesmas condições de apresentação e submissão.

#### Scenario: Proprietário consulta suporte para um fotógrafo

- **WHEN** executa uma consulta explícita
- **THEN** vê apenas o resumo autorizado e os controles condicionados ao estado retornado

### Requirement: Apresentação responsiva do ciclo de encerramento

O console SHALL mostrar os estados, datas e bloqueios do ciclo e as contagens observadas para as operações. A apresentação SHALL preservar as confirmações e os fatores das ações e manter a recuperação distinta da reabertura.

#### Scenario: Proprietário consulta um ciclo com exclusão em andamento

- **WHEN** a resposta autorizada informa um lote com total e quantidade de arquivos verificados
- **THEN** o console apresenta as contagens verificadas com uma indicação de progresso, sem declarar a operação concluída antes de o servidor retornar a conclusão
