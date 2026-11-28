# Plano do inventário protegido de capacidade

## Estado e limite

A task 4.4 prepara uma operação de inventário localmente revisável; nenhum host foi acessado, workflow foi despachado ou recurso operacional alterado. A capacidade atual do servidor continua desconhecida. O resultado futuro mede fatos para revisão humana; não aprova automaticamente um ensaio nem substitui a autorização operacional específica da task 4.5.

## Canal escolhido

Acrescentar a operação enum `backup-capacity-inventory` ao workflow `.github/workflows/production-app-compose-bridge-install.yml` e ao helper já pinado `scripts/production_app_preflight_support.py`. Esse canal já exige `workflow_dispatch` na `main`, CI verde no SHA exato em dois pontos do fluxo, environment `production`, SSH protegido, checkout limpo no host, helper vinculado ao blob do SHA e lock comum. O runner `scripts/install-prod-app-compose-bridge.sh` entrega somente o objeto Git pinado ao helper. Isso evita um segundo SSH/transportador e não usa `production-app-handoff-recovery`, cujo contrato depende da saúde/API do banco.

O novo modo não recebe fingerprint de aprovação de mutação, recibo, caminho, service, SQL ou argumento de container. O workflow somente admite o enum fixo e exige que fingerprint/recibo permaneçam vazios. Não instala wrapper, migration, configuração ou runtime. O modo coleta dados; não inicia o ensaio. A aprovação do environment é necessária para o acesso futuro pelo canal, e autorização operacional própria segue exigida antes de qualquer provisionamento.

## Contrato de saída sanitizado

O resumo inclui somente:

- SHA da revisão e instante UTC, arquitetura, número de CPUs lógicas, carga de 1/5/15 minutos em milésimos e memória total/disponível em bytes;
- total/disponível em bytes e inodes do filesystem referido pelo Docker Root Dir, sem revelar seu caminho;
- contagens de containers por estado, volumes e redes; portas de host publicadas pelo Docker e portas TCP/UDP em escuta, como números sem IP, processo, nome ou container;
- contagem/estado/health do serviço fixo Compose `markina-gallery/db` e `SHOW server_version` somente se houver exatamente um container em execução e saudável;
- completude (`complete`/`partial`), avaliação constante `review_required` e fingerprint SHA-256 do snapshot sanitizado.

Se o PostgreSQL estiver ausente, ambíguo, parado ou sem healthcheck saudável, a coleta pode reportar estado e versão `unavailable`, marcar `partial` e manter a avaliação `review_required`; nenhuma dessas condições vira zero, `healthy` ou aprovação. Falha de leitura de CPU/memória, Docker root, inventário Docker ou sockets retorna apenas código estático sanitizado. Não se imprime stderr/stdout bruto, nomes/IDs de containers ou volumes, labels, mounts, caminhos, endereços, variáveis de ambiente, configuração Compose renderizada, logs, credenciais, queries ou linhas de negócio.

## Comandos e impacto

A coleta primeiro lê somente o metadata local de `docker context inspect default` e exige o endpoint exato `unix:///var/run/docker.sock`; endpoint ausente, malformado ou diferente produz erro estático sem imprimir o valor. Cada comando subsequente usa `docker --host unix:///var/run/docker.sock`, sem depender do contexto selecionado nem de `DOCKER_HOST`, evitando combinar CPU/memória do host com recursos de daemon remoto. A referência oficial documenta `--host` como seleção explícita do socket do daemon e o socket Unix como padrão em Linux; `context inspect --format` aceita template Go: [Docker CLI](https://docs.docker.com/reference/cli/docker/) e [docker context inspect](https://docs.docker.com/reference/cli/docker/context/inspect/).

As consultas fixas são `docker info`, `docker ps`, `docker volume ls`, `docker network ls`, `docker inspect` do serviço fixo, `docker exec ... psql ... SHOW server_version` e `ss -H -lntu`. Comandos têm argumentos fixos, timeouts e erros estáticos. Não usa `docker stats`, `docker compose up/down`, `exec` com shell de aplicação, `pg_dump`, `pg_restore`, DDL, filesystem walk, `systemctl`, ou API de negócio. A consulta SQL não lê linhas nem altera configuração. O helper comum mantém o lock de release existente durante a leitura.

O inventário não calcula limiar de prontidão, tamanho de dump futuro, margem mínima, reserva de CPU/memória/disco, vida útil ou política de limpeza do ensaio. Esses limites não foram aprovados. Os valores coletados devem ser comparados com o plano isolado e seu envelope explicitamente aprovado; até lá, o resultado é apenas diagnóstico e a task 4.5 permanece bloqueada.

## Validação local

Testes sintéticos cobrem parsing e validação do contrato, endpoint local fixo, recusa de contexto remoto sem exposição de seu valor e interrupção antes das consultas ao daemon, ausência de nomes/IDs/caminhos/env, estados e portas concorrentes, PostgreSQL ausente/ambíguo/inválido, erros sanitizados, modo sem argumentos extras e ausência de comandos mutáveis. Eles não provam conectividade, permissão, estado ou capacidade atuais do host. A task 4.4 só fecha após revisão/merge, CI verde da `main` no SHA exato, execução pelo canal protegido e revisão do resumo/fingerprint pelo proprietário.

## Relação com o bootstrap 1.4

O canal de inventário apenas prepara dados. Não restaura PostgreSQL e não é o workflow dedicado de bootstrap da task 1.4. Um bootstrap ainda depende da configuração/credencial Restic-Rclone recuperável fora do host, identidade e acesso autorizados, alvo isolado fixo com capacidade/limites, contrato verificável de limpeza e recibos sanitizados. Esses pré-requisitos não existem comprovados nesta worktree; não criar inputs secretos, caminho de alvo, mount ou workflow que aparente ser executável antes de resolvê-los.
