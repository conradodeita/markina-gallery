## ADDED Requirements

### Requirement: Início progressivo do envio de JPEGs em pasta pública

O editor da etapa Imagens SHALL iniciar o cadastro e a transferência de cada JPEG inédito de uma pasta pública após a sua conferência individual. Se ainda houver JPEGs para conferir, a interface MUST NOT aguardar a conferência de toda a seleção para iniciar esse envio. O cartão SHALL distinguir preparação e conferência de transferência e identificar o total de fotos com envio confirmado pelo servidor quando houver falha.

#### Scenario: Conferência restante em um lote grande

- **WHEN** o fotógrafo seleciona vários JPEGs em uma pasta pública e o primeiro arquivo inédito já foi conferido
- **THEN** o editor cadastra e inicia a transferência desse arquivo enquanto os demais ainda aguardam conferência
- **AND** a conferência e a transferência têm textos de progresso distintos

#### Scenario: Seleção mista com conteúdo repetido

- **WHEN** a seleção de uma pasta pública contém JPEGs inéditos e JPEGs com bytes já existentes na pasta ou repetidos na própria seleção
- **THEN** o editor envia os inéditos à medida que forem conferidos e apresenta uma única confirmação para as repetições, com sua quantidade e o possível consumo de créditos
- **AND** se o fotógrafo confirmar, cada repetição é cadastrada e transferida como intenção própria com autorização explícita
- **AND** se o fotógrafo cancelar, somente os repetidos são ignorados e o resultado os apresenta separadamente dos envios

#### Scenario: Falha de conferência individual

- **WHEN** a leitura de um JPEG em uma pasta pública falha localmente
- **THEN** o editor identifica a falha daquele arquivo, continua com os demais e contabiliza somente os envios confirmados.
