## ADDED Requirements

### Requirement: Apresentação responsiva do diretório do proprietário

O console SHALL indicar o contexto do proprietário e apresentar busca, resultados e resumo no espaço autorizado. A consulta de contas SHALL continuar explícita. Sessões sem a capability exigida SHALL NOT montar o diretório.

#### Scenario: Proprietário consulta uma conta

- **WHEN** o proprietário aplica um filtro ou escolhe a organização e abre um resultado
- **THEN** a interface apresenta a identificação, a disponibilidade e o encerramento do resultado e os dados mínimos do resumo retornado
- **AND** vazio, indisponibilidade e revalidação continuam visíveis, sem preencher campos com valores inferidos
