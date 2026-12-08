## ADDED Requirements

### Requirement: Foto da entrada antes da autenticação

A entrada anônima SHALL usar a foto salva em Marca e aparência quando o resolvedor existente identificar o tenant ativo pelo endereço canônico ou pela origem pública configurada de um único tenant legado. Essa resolução SHALL expor somente a foto da entrada, com resposta privada sem cache, e MUST NOT escolher uma conta em endereço desconhecido, reservado, fechado ou ambíguo.

#### Scenario: Entrada direta no endereço reconhecido
- **WHEN** uma pessoa abre a entrada em navegador elegível, sem sessão, em endereço resolvido para o tenant ativo com foto configurada
- **THEN** a resposta inclui a URL da foto e a imagem vem do armazenamento daquele tenant, com o enquadramento existente
- **AND** a entrada de smartphone permanece sem requisição da foto

#### Scenario: Endereço sem tenant resolvido ou convite inválido
- **WHEN** o endereço não resolve uma conta ou há convite explicitamente inválido
- **THEN** a entrada usa a imagem padrão e a rota da imagem não serve arquivo de nenhuma conta sem contexto válido

#### Scenario: Sessão ou convite válido
- **WHEN** já existe um contexto autorizado por sessão ou convite válido
- **THEN** preserva a marca desse contexto e o isolamento dos demais ativos
