# Proposal

## Why

O fluxo vigente de produção é API/web-only e recusa migrations, alterações de Docker/Compose e workers. A integração do backup PostgreSQL global contém exatamente essas superfícies; sem um contrato de release separado, o gate atual deve continuar recusando o candidato.

## What Changes

Reconciliação do transporte após47120087838: operações B1 no host usarão o environment production, onde já existem SSH restrito e revisão pelo mesmo proprietário; global-backup-release permanece revisão do bundle. Corrigir o wrapper/launcher para opcode fechado e JSON puro no stdin, sem novas credenciais. Novos planos usarão namespace por SHA para preservar a preparação98319d94 já instalada. Desenvolvimento local/CI integra a continuação autorizada; instalação da extensão do wrapper e nova unidade remota exigem plano e aprovação próprios.

Atualização autorizada em 01/12/2026: implementar localmente a transição coordenada da candidata conjunta pelo canal B1, incluindo os hotfixes, carteira finita e bindings/Rclone da main fb404f89, com lista exata de paths e manifesto de blobs do SHA final. Substitui somente a vedação de pacote misto para esta transição; o gate API/web convencional permanece intacto. Cadeia explícita candidata 0127–0133. Implementação local e CI autorizadas; sem autorização de provisionamento, migration, deploy ou ativação.

- Propor uma unidade de release protegida, vinculada a SHA/CI/inventário, para publicar a capacidade de backup global sem ampliar o release API/web existente.
- Definir a ordem explícita das migrations `20261127_0127` → `20261128_0128` → `20261128_0129`, das imagens imutáveis e do target `backup-worker`, incluindo compatibilidade e recuperação sem downgrade inseguro.
- Manter a rotina de backup inativa até que os gates próprios de destino, custódia, capacidade e ensaio estejam satisfeitos; separar publicação de código de ativação operacional.
- Registrar a autorização do proprietário para restore isolado somente em desenvolvimento/testes locais: usar o snapshot validado mais recente sem fallback, remover recursos e recibos transitórios imediatamente e preservar somente o registro operacional mínimo sanitizado. Essa autorização não cobre host, deploy, migration operacional ou Drive real.
- Preservar o workflow `production-app-compose-bridge-install` como canal de suporte/inventário, sem convertê-lo implicitamente em deploy da aplicação.
- Não alterar allowlists, workflows, imagens, banco ou produção nesta proposta. A arquitetura sugerida é para revisão; nenhum release está autorizado.

## Capabilities

Continuação local autorizada em 01/12/2026: preparar em memória modelos reproduzíveis dos writers B1 a partir de identidades e fingerprint explícitos, reaproveitando a tradução/prova da adoção API/web sem ampliar os comandos operacionais desse canal. O resultado contém configuração privada e permanece pendente de resolução Compose, revisão e autorização operacional; não instala arquivos nem altera produção.

### New Capabilities

### Modified Capabilities

- `deployment-operations`: especificar o release protegido do pacote global PostgreSQL com schema e worker, separado do contrato API/web.

## Impact

Escopo potencial de implementação: workflow/classificador e helpers de release, `backend/Dockerfile`, `docker/docker-compose.yml`, as migrations e os serviços do backup global, testes de política/compatibilidade e documentação de rollback. A proposta exige manter exatos o escopo, o SHA e os artefatos; execução de migrations, acesso ao host, alteração de credenciais e ativação em produção permanecem gates operacionais próprios.

Continuação aprovada em 02/12/2026: implementar e validar localmente/CI o instalador dos quatro modelos de consumidores B1 já comprovados. Reutilizar preparador/resolver/comparador existentes; publicar conjunto privado imutável por SHA e digest de runtime em área B1 separada, sem alterar ponte API/web ou serviços. A aprovação cobre contrato e implementação local/CI; instalação no servidor e comandos de quiescência/publicação mantêm gates próprios.

Correção de raiz aprovada em 02/12/2026: usar /var/lib/markina-gallery/b1-writer-models, com ancestrais root, preservando deploy-state pertencente ao usuário da aplicação. Proprietário autorizou instalação somente dos quatro modelos após CI/gates, sem parada/restart/publicação de serviços. Não alterar propriedade/permissões dos diretórios existentes.

Continuação de6.4: coordenador local de parada B1 por fronteiras injetadas, sem CLI/SSH. Conferir os seis escritores/modelos e capacidade de saída graciosa antes de sinais; terminar entrada API primeiro, depois consumidores, sem kill ou fallback. Ausência de saída/sessões conferidas bloqueia migration. Implementação local decorre do contrato de drenagem já aprovado; execução no host continua gate próprio e ajuste legado sem handler continua bloqueador, não exceção.

Transição inicial legada aprovada para preparação local em02/12/2026: complementar o coordenador normal com uma função separada para o ajuste antigo identificado. Exigir manutenção, produtores parados e fila/transações vazias revalidadas antes de SIGINT; aceitar somente exit130 na imagem legada comprovada. Sem kill forçado, restart ou mudança em jobs. O adapter remoto e janela permanecem gates próprios.

Adapter B1 de observação local: concretizar coleta Docker por socket Unix fixo e consulta PostgreSQL somente leitura, com bindings/identidades explícitos e saída sanitizada para os coordenadores existentes. Preparar candidata de manutenção em memória a partir de hashes aprovados, preservando a configuração Nginx; não aplicar candidata nem executar sinais neste recorte. O Nginx atual tem binds somente leitura, portanto a escrita histórica dentro do container não é reutilizável.

Continuação local de manutenção: preparar em memória um par de modelos original/candidato Nginx B1, reutilizando resolução Compose e prova semântica existentes. Fixar identidade/configuração do proxy e preservar imagem, ambiente, redes, políticas, porta loopback8080 e binds mime/server; alterar somente a origem do bind nginx.conf para caminho privado derivado do hash da candidata. Não instalar arquivos, alterar snapshots de provenance, ampliar o bridge API/web ou recriar serviços. A aplicação/reversão exige janela e autorização operacional próprias.

Concretização local do executor dessa manutenção: instalar conjunto privado imutável e journal em raiz B1 própria, com SHA/fingerprint e lock comum real; aplicar/reverter somente o Nginx Markina por modelos exclusivos, com SIGQUIT sem força, prova de saída normal, validação semântica/bytes/redes/peers e HTTP local/público. Recibos anteriores aos comandos impedem repetição cega após resultado incerto. Não fornecer CLI remota ou habilitar operação em produção por esta implementação; o wrapper protegido futuro deverá conferir SHA/CI/aprovação operacional.

## Contrato adicional aprovado — peers históricos parados

Em03/12/2026 o proprietário autorizou expressamente o ajuste restrito descrito no plano: reconhecer apenas containers históricos individualmente inventariados e comprovadamente parados/intactos, manter recusa de duplicatas desconhecidas/ativas e integrar por CI. Não autoriza deploy, migration ativa ou remoção de containers. Tarefa25 limita-se a esse contrato e substitui somente a ausência de representação dos peers históricos anteriores no observador; a retenção futura criada pela própria publicação continua com os guards próprios do programa.

## Pré-validação protegida da janela

Adicionar somente ao canal operacional B1 um modo de pré-validação sem efeitos, aprovado/restrito por identidade real do workflow, compartilhando checks com a publicação. É resposta à ausência de diagnóstico da recusa pré-operacional47233863680; não declara causa corrigida sem evidência. Aprovação desse modo não autoriza publicação mutável. Em falha, registrar tipo/status/frames internos sanitizados para localizar o contrato afetado sem vazar credenciais. A autorização vigente do proprietário cobre continuar esta entrega e aprovar revisões reais em seu nome; não afrouxa CI, privacidade, identidade de programa, guards ou dados.

## Continuidade após expansão comprovada do schema

Preparar uma publicação B1 nova para o caso em que a migração protegida terminou e a tentativa recusou antes de iniciar a troca de qualquer serviço. É o estado registrado para a execução `47308398162`. O objetivo é publicar os serviços no banco que já está em `20261201_0133`, com aprovação própria e sem uma segunda fase de dados. O fluxo inicial continua exigindo `20261113_0126`.
