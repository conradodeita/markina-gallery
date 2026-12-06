# Spec Delta

## ADDED Requirements

### Requirement: Miniatura administrativa opcional com contingência

A prévia administrativa SHALL aceitar a escolha de miniatura local já gerada de até 480 px de largura. Na ausência de miniatura pronta e válida no disco, SHALL usar somente a prévia administrativa local existente. Ambas SHALL preservar autorização administrativa, isolamento por tenant, estado de arquivo frio, auditoria e headers privados; nenhuma SHALL entregar original, gerar imagem em HTTP ou restaurar arquivo frio.

#### Scenario: Miniatura pronta
- **WHEN** o fotógrafo autorizado solicita a versão miniatura de uma prévia disponível com miniatura pronta e local
- **THEN** recebe o JPEG da miniatura e os headers privados existentes, sem receber a prévia maior nem original

#### Scenario: Miniatura ausente ou indisponível
- **WHEN** a miniatura não está pronta, não tem arquivo local ou possui caminho inválido e existe prévia administrativa válida e local
- **THEN** recebe somente a prévia administrativa existente, inclusive quando ela é a capa retida de uma pasta arquivada

#### Scenario: Nenhum derivado disponível
- **WHEN** a autorização permite a foto mas não há miniatura nem prévia administrativa pronta e válida no disco
- **THEN** a rota retorna indisponibilidade sem entregar original nem gerar ou restaurar derivado

#### Scenario: Tentativa sem autorização
- **WHEN** sessão anônima, cliente ou fotógrafo de outro tenant solicita miniatura de uma foto
- **THEN** a rota nega o acesso sem entregar bytes da imagem

#### Scenario: Cliente existente da API
- **WHEN** a rota administrativa é chamada sem escolher tamanho
- **THEN** mantém a prévia administrativa e o comportamento anterior, sem trocar a imagem por miniatura
