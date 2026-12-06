# Spec Delta

## ADDED Requirements

### Requirement: Capas reais nas galerias recentes da Visão geral

A Visão geral SHALL apresentar a capa autorizada de cada uma das até cinco galerias recentes do tenant autenticado, quando disponível. Os cards SHALL preservar fotografia integral, estado, nome e atalho da galeria. Ausência SHALL aparecer como “Sem capa” e falha de entrega SHALL aparecer como “Capa indisponível”, sem bloquear os demais cards.

#### Scenario: Galeria com capa disponível
- **WHEN** o fotógrafo abre a Visão geral com uma capa pronta e local
- **THEN** o resumo informa a URL autenticada e o card exibe a fotografia correspondente, preservando estado e atalho

#### Scenario: Galeria sem capa pronta ou com capa arquivada
- **WHEN** a resolução vigente não encontra capa pronta e disponível localmente
- **THEN** o resumo informa capa nula e o card apresenta “Sem capa”, sem tentar original ou serviço remoto

#### Scenario: Entrega de imagem falha
- **WHEN** a requisição da capa falha depois de o resumo carregar
- **THEN** somente a imagem daquele card apresenta “Capa indisponível” e seu atalho continua disponível

#### Scenario: Outra conta possui capa
- **WHEN** um fotógrafo consulta a Visão geral e outro tenant possui galerias com capas
- **THEN** nenhuma galeria ou URL de capa do outro tenant aparece no resumo

### Requirement: Carregamento independente das capas da Visão geral

As capas SHALL carregar progressivamente por URLs do resumo, com decodificação assíncrona e espaço reservado, sem consultas adicionais de detalhes por galeria e sem bloquear métricas, carteira ou atalhos. O resumo SHALL manter seu limite de cinco galerias e SHALL NOT ler arquivos de imagem, gerar derivados ou aguardar as imagens para responder.

#### Scenario: Imagens ainda carregando
- **WHEN** o resumo já foi recebido mas as imagens ainda não terminaram
- **THEN** os cards, indicadores e atalhos são utilizáveis e há indicação de carregamento no espaço reservado da capa

#### Scenario: Miniatura disponível
- **WHEN** o navegador solicita uma capa da Visão geral
- **THEN** prefere a miniatura já gerada e mantém o carregamento lazy sem consultar o editor ou o detalhe da galeria
