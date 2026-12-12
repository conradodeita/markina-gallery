# Spec Delta

## ADDED Requirements

### Requirement: Biblioteca visual de ícones para benefícios de pacotes

O Console do Proprietário SHALL apresentar uma grade expansível de ícones por benefício, com desenho e nome em cada opção, incluindo o padrão e os ícones já existentes. A grade SHALL ajustar suas colunas à largura disponível e oferecer foco visível e seleção via teclado e toque. O catálogo SHALL exibir o identificador permitido gravado no benefício ou a confirmação padrão quando estiver ausente.

#### Scenario: Escolha pelo desenho

- **WHEN** o proprietário abre o seletor de um benefício
- **THEN** a grade mostra as opções visuais, incluindo grupo de pessoas, dinheiro, cartão, Pix, boleto, galeria privada, escola, corrida, formatura, busca facial e WhatsApp
- **AND** a opção escolhida aparece no resumo e pode ser alterada sem mudar as escolhas dos outros benefícios

#### Scenario: Persistência das opções

- **WHEN** o proprietário salva um benefício com um identificador disponível
- **THEN** o identificador é gravado com seu texto e lido na edição e no cartão do fotógrafo
- **AND** a API recusa identificadores fora da biblioteca

### Requirement: Orientação para a configuração comercial do pacote

O editor de pacotes SHALL conferir a configuração comercial antes de enviar a mutação e indicar como corrigir preço, moeda, quantidade ou estado inválido, preservando as regras do servidor e o preenchimento explícito da moeda.

#### Scenario: Preço e moeda em conjunto

- **WHEN** o proprietário configura um preço ou uma moeda sem preencher o outro campo
- **THEN** o editor mantém o rascunho e informa qual valor precisa ser preenchido
- **AND** ao informar preço válido em centavos e moeda de três letras, o editor envia os dois valores ao confirmar a mutação

#### Scenario: Pacote inativo sem preço

- **WHEN** o proprietário mantém preço e moeda vazios num pacote inativo
- **THEN** o editor permite confirmar e envia preço e moeda ausentes
- **AND** se o proprietário tentar ativar o pacote nessas condições, o editor informa a necessidade de preencher o preço
