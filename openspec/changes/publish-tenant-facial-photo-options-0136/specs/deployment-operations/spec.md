## MODIFIED Requirements

### Requirement: Interrupção restrita dos escritores antes da migration

O deploy autorizado SHALL construir imagens antes da janela e interromper somente API/workers ativos do projeto `markina-gallery`, verificando a parada antes do Alembic. Jobs duráveis permanecem para retomada compatível; serviços, volumes, Evolution e projetos vizinhos MUST ser preservados. Falha de parada MUST impedir a migration, e schema alterado MUST impedir retorno automático a binário incompatível. Exclusivamente a expansão `20261207_0135 → 20261209_0136` SHALL admitir escritores ativos sob o contrato específico de compatibilidade, contenção limitada e aprovação desta publicação.

#### Scenario: Escritores interrompidos
- **WHEN** as imagens estão prontas e os escritores exclusivos são interrompidos e conferidos
- **THEN** a migration pode iniciar, seguida dos binários compatíveis e dos testes de aceite

#### Scenario: Escritor ainda ativo
- **WHEN** algum escritor continua em execução ou sua parada falha, sem que todos os requisitos da exceção exclusiva de 0136 estejam comprovados e aprovados
- **THEN** Alembic não é executado e a falha é registrada para recuperação segura

#### Scenario: Exceção exclusiva da expansão 0136
- **WHEN** o schema de entrada é exatamente 0135, o conteúdo de 0136 está fixado, a compatibilidade dos runtimes efetivos foi provada e o proprietário aprovou inventário, limites e plano específicos
- **THEN** somente essa expansão pode executar com os escritores ativos, preservando buscas e jobs e sem ampliar a exceção para outra migration

### Requirement: Parada graciosa do worker durante a migration

O sistema SHALL aguardar o ciclo de trabalho em andamento antes de parar o worker geral da Markina para a migration, e SHALL interromper o release antes de alterar o schema se o container não sair com código zero dentro do timeout explícito. Na exceção exclusiva e aprovada da expansão `20261207_0135 → 20261209_0136`, o worker SHALL permanecer em execução sob o contrato específico de compatibilidade e contenção limitada.

#### Scenario: Worker conclui o ciclo atual
- **WHEN** o worker recebe SIGTERM durante uma tarefa durável
- **THEN** termina o ciclo em andamento, não inicia outro e sai com código zero antes da migration

#### Scenario: Worker excede o timeout de parada
- **WHEN** o worker não sai com código zero após o timeout configurado
- **THEN** a migration não é iniciada e o runtime anterior é restaurado

#### Scenario: Transição autorizada do worker legado sem handler SIGTERM
- **WHEN** o proprietário autoriza explicitamente indisponibilidade e interrupção do worker legado, sua imagem/source são os inventariados, a API está pausada, não há tarefa ativa/elegível nas filas e o processo principal está ocioso
- **THEN** o executor MAY usar SIGINT por opt-in específico e aceitar exclusivamente saída `130` para esse legado antes da migration, preservando filas e histórico; timeout, SIGKILL, trabalho ativo ou identidade divergente MUST abortar e recuperar o runtime anterior

#### Scenario: Worker preservado na expansão 0136
- **WHEN** todos os requisitos da exceção exclusiva de 0136 estão comprovados e aprovados
- **THEN** nenhum sinal, parada, recriação ou troca de imagem é enviado ao worker geral ou aos workers faciais e de ajuste

## ADDED Requirements

### Requirement: Aprovação específica da publicação dos interruptores faciais

O canal dos interruptores SHALL separar inventário, preparo, publicação e recuperação, fixando SHA integrado na main, CI push aprovada, artefatos e fingerprint atual. Aprovação de código ou CI SHALL NOT autorizar operação no host, migration ou deploy. Cada operação protegida SHALL respeitar sua aprovação humana e o lock global existente.

#### Scenario: Main validada sem aprovação operacional
- **WHEN** a CI do produto está verde, sem inventário e plano de produção aprovados
- **THEN** o canal permite somente preparação local/CI e não executa operações no host

#### Scenario: Inventário diverge durante a execução
- **WHEN** schema, imagens, configurações, peers ou fingerprint diferem do inventário aprovado
- **THEN** o canal recusa os efeitos correspondentes e exige nova revisão, sem substituir a identidade esperada
- **AND** o diagnóstico SHALL distinguir a fronteira de conferência e divulgar somente fases/campos de vocabulário fechado, hashes, contagens e identidades técnicas, sem valores privados de configuração

#### Scenario: Preparo interrompido sem manifesto confirmado
- **WHEN** um preparo falha e não há recibo de conclusão dos candidatos
- **THEN** o inventário posterior SHALL observar somente as tags exatas da operação, distinguindo referências legadas e da revisão atual, e informar sua presença sem adotar, reutilizar ou remover imagens automaticamente
- **AND** erro ao consultar o daemon SHALL bloquear o inventário em vez de significar ausência de imagem

#### Scenario: Candidatos de tentativa anterior preservados
- **WHEN** uma nova revisão de suporte prepara candidatos para o mesmo produto e existem imagens de tentativa anterior
- **THEN** suas referências SHALL ser isoladas por produto e revisão de suporte, preservando todas as imagens anteriores
- **AND** as duas referências novas SHALL ser conferidas antes de probes, compilação ou marcação de imagens-base; referência atual ocupada SHALL recusar sem reutilização, sobrescrita ou exclusão

#### Scenario: Manifestos de duas revisões coexistem
- **WHEN** uma revisão autorizada consulta ou prepara artefatos para o produto
- **THEN** o canal SHALL selecionar o manifesto pela combinação do produto e do SHA de suporte aprovado e gravar novo manifesto somente nesse caminho, em criação exclusiva após o preparo e a revalidação
- **AND** na ausência do arquivo específico, um manifesto legado válido SHALL ser aceito exclusivamente para a revisão nele registrada e SHALL permanecer no caminho original, com conteúdo e fingerprint preservados
- **AND** se houver apenas manifesto válido de outra revisão, inventário e preparo SHALL tratar o manifesto da revisão solicitada como ausente, enquanto publicação e recuperação SHALL exigir um manifesto correspondente

#### Scenario: Manifesto inválido ou fora da revisão
- **WHEN** o manifesto específico é ilegível, inválido ou diverge do SHA de suporte, ou o manifesto legado consultado é ilegível ou inválido
- **THEN** o canal SHALL recusar a operação em vez de tratar erro como ausência, buscar outra origem, gerar imagens ou executar publicação ou recuperação

### Requirement: Expansão 0136 com compatibilidade e contenção limitadas

A expansão SHALL adicionar somente as duas preferências de tenant com padrão verdadeiro, preservando consumidores antigos e novos. O executor SHALL limitar espera de lock e duração do DDL, conferir revisão e conteúdo exatos e comprovar atomicidade. Falta de lock, revisão divergente ou incompatibilidade SHALL abortar sem encerrar sessões, cancelar buscas ou atualizar workers.

#### Scenario: Busca em andamento durante a expansão
- **WHEN** uma busca admitida continua sendo processada por seu worker e a expansão obtém o lock dentro dos limites aprovados
- **THEN** os mesmos consumidores permanecem ativos e a busca pode concluir sob os controles existentes, com dados, filas e referências preservados

#### Scenario: Contenção no tenant
- **WHEN** uma transação impede o lock necessário à expansão
- **THEN** a expansão termina no limite aprovado, sem encerrar a transação concorrente, sem estado parcial e sem laço automático de tentativas que prolongue o bloqueio

#### Scenario: Expansão já aplicada
- **WHEN** uma retomada encontra exatamente 0136 e as duas colunas com contratos esperados
- **THEN** o executor confere o journal e não reaplica DDL nem carimba manualmente a revisão

### Requirement: Troca de API e web preserva o runtime facial existente

A publicação SHALL trocar somente API/web previamente conferidas, preservando código facial efetivo, dependências, modelos e correções já publicadas. Workers, banco, Redis, volumes, capacidade e terceiros SHALL manter suas identidades/configurações. O impacto temporário de API/web SHALL ser informado e aprovado; qualquer necessidade de interromper busca admitida SHALL bloquear a troca.

#### Scenario: Candidato remove uma correção de produção
- **WHEN** a comparação do artefato com fontes/imagens efetivos encontra regressão ou divergência não autorizada
- **THEN** a preparação falha antes da troca e preserva a versão saudável

#### Scenario: Candidatos parados durante a conferência após backup
- **WHEN** os dois candidatos foram criados e o backup terminou antes da expansão
- **THEN** a revalidação confere novamente identidade, papel, nome, imagem, marcador, configuração, redes e estado criado/parado dos dois IDs preparados antes de excluí-los da comparação de peers, mantendo o fingerprint aprovado e recusando candidato alterado, contêiner adicional ou drift dos demais serviços antes de migration ou troca

#### Scenario: Busca concorrente com a troca
- **WHEN** uma busca já admitida está em processamento durante a troca autorizada de API/web
- **THEN** seu worker e seus dados permanecem ativos e o resultado pode ser retomado após a troca, sem cancelamento, nova referência, perda de consentimento ou alteração de preferência

#### Scenario: Conclusão operacional
- **WHEN** a troca termina
- **THEN** o recibo confere identidades dos peers, schema, saúde local/HTTPS e disponibilidade autenticada quando houver sessão autorizada, distinguindo prova técnica de aceite do proprietário e sem criar buscas reais como teste

### Requirement: Recuperação dos interruptores mantém a expansão e os dados

A recuperação SHALL usar contêineres originais compatíveis e identidade/fingerprint próprios, restaurando somente API/web. SHALL preservar 0136 e quaisquer preferências salvas, sem downgrade, restauração de banco, limpeza de fila ou exclusão de artefatos. Estado incerto SHALL impedir nova mutação automática e exigir diagnóstico.

#### Scenario: Falha de saúde após a troca
- **WHEN** o candidato não passa nos critérios e a recuperação correspondente foi autorizada
- **THEN** API/web originais podem retornar sob o schema expandido comprovadamente compatível, preservando consumidores, dados e preferências

#### Scenario: Preferências restritas já salvas
- **WHEN** a recuperação encontra uma preferência desligada que a API antiga não aplica
- **THEN** o fluxo registra a incompatibilidade funcional e bloqueia a recuperação automática para a API antiga, sem religar preferências ou remover colunas
