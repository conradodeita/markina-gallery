# Validação do controle de cadastro

## Implementação e regressões focadas

- **Backend** — 83 testes aprovados em PostgreSQL 17.11 descartável, cobrindo cadastro, Turnstile, autorização do console e migration, inclusive fechamento antes e depois do commit de um cadastro concorrente. Quatro testes do controle aprovados também no SQLite. A recuperação por e-mail foi testada com outbox sintética e o cadastro fechado. Nenhum e-mail foi enviado.
- **Banco** — Upgrade aditivo 0137 → 0138, registro inicial fechado, recusa de ID fora do singleton, downgrade sem histórico e bloqueio de downgrade após uma mudança auditada. O código anterior da API do editor 0137, inalterado no recorte entre o produto publicado e a base da prova, leu tenant, proprietário e carteira no schema expandido. O smoke SQL offline da CI preserva as provas históricas e inclui o novo head.
- **Frontend** — 60 regressões focadas aprovadas em Configurações, cadastro e entrada, incluindo visibilidade, confirmação, gravação, recarga e fechamento. Build de produção, typecheck e lint dos arquivos alterados aprovados. A execução global de lint observou avisos preexistentes fora deste recorte.
- **Escopo** — OpenSpec estrito e Ruff nos arquivos modificados aprovados. A revisão reaproveitou as provas existentes de tenant e não exigiu reexecução do ensaio ARM64 do catálogo, exercício histórico do Workspace aposentado ou ensaio de backup amplo.

## Compatibilidade encontrada pela CI

A execução [49115559146](https://github.com/conradodeita/markina-gallery/actions/runs/49115559146) aprovou frontend, lint do backend, OpenSpec, Gitleaks e imagens AMD64/ARM64. Os shards de backend apontaram inventários explícitos que precisavam incluir o singleton global e fixtures que ainda tratavam 0137 como head. A correção preserva a configuração na limpeza e no reset, classifica a relação como global para recuperação seletiva e atualiza a revisão dos demos locais. As provas históricas montam apenas os ancestrais da revisão aprovada para cada executor. As travas dos publicadores históricos continuam rejeitando o grafo atual.

As regressões direcionadas do ajuste passaram em PostgreSQL descartável, incluindo limpeza, reset do proprietário, contratos de migração 0135–0137, promoção para 0138 e continuidade de buscas faciais já reivindicadas. A prova facial usa NumPy na mesma versão da CI. Os skips condicionais locais não foram contados como aprovações.

## Prontidão operacional observada em 13/12/2026

Leitura da produção existente no Oracle, sem escrita. O esquema ativo era 0137. O proxy do projeto continuava em 127.0.0.1:8080 e a API em markina estava saudável. A interface do portal respondeu 200 em `markina.pickyourpic.com.br/photographer-signup` e 404 no domínio raiz. A API pública de configuração retornou 404 em markina. A leitura da configuração reportou SMTP pronto, com Turnstile, envio do OTP e retenção do cadastro desligados. O domínio raiz ainda não estava na lista de origens adicionais da API. O status configuracional do SMTP não comprova entrega de e-mail.

A conta proprietária não tinha host canônico explícito. Seu endereço atual resolvia pelo fallback de conta única. Como esse fallback deixa de funcionar com um segundo tenant ativo, o código exige uma vinculação explícita e ativa antes da abertura. A reserva comum impede o prefixo legado `markina` e a ativação pelo console impede atuação sobre a própria conta do proprietário. A próxima fase precisa de um procedimento protegido para vincular o endereço existente ao mesmo tenant, com verificação de links públicos antes da abertura. Uma reserva genérica ou troca do domínio principal pode interromper o fluxo legado.

| Gate | Evidência reutilizável | Lacuna para abertura |
| --- | --- | --- |
| Ingresso, carteira e isolamento | `add-photographer-signup-portal/validation.md` e `add-small-multi-photographer-pilot/tasks.md` 7.2 e 8.2c | Uma jornada sintética no ingresso aprovado após ativação controlada dos canais |
| Ingresso HTTPS do tenant | `enable-tenant-subdomain-ingress/tasks.md` 3.2 comprova o DNS wildcard no contexto registrado | Vincular o endereço legado, comprovar TLS e rota efetiva sem fallback cruzado, e confirmar a origem HTTPS escolhida para o cadastro |
| Turnstile, e-mail e retenção | Testes anteriores de OTP cifrado, expiração e validação do desafio | Configurar os canais autorizados e observar em uma jornada sintética o recebimento de OTP e a recuperação, verificando o worker de retenção sem enviar a clientes reais |
| Backup e arquivo frio | Evidências vigentes em `prove-open-source-backup-and-recovery`, `add-open-source-global-postgresql-backup` e `add-gallery-media-archive` | Reconciliar backup, readback, restauração e recuperação da mídia sintética com os requisitos R14 da task 8.3. Usar o canal operacional vigente. O runtime de backup anterior foi aposentado e seu ensaio não deve ser repetido |
| Recuperação seletiva | A prova local com dois tenants já foi registrada na task 3.7 | A execução protegida da task 3.7c segue sem aceite comprovado no repositório e é exigida antes da abertura comercial |

## Sequência de publicação a preparar

1. Integrar o candidato com CI do SHA exato e revisão. Preparar o canal protegido para a migração aditiva 0137 → 0138, com inventário/fingerprint atualizado e autorização da publicação. Os publicadores anteriores pinados em 0137 continuam reservados à sua janela original.
2. Manter as autorizações de cadastro e recuperação desligadas e o checkbox desmarcado durante a atualização. Aplicar somente a expansão 0138 e validar saúde, rotas do proprietário e configuração fechada. Se houver regressão, fechar o ingresso no runtime, se aplicável, e restaurar os artefatos anteriores pelo fluxo protegido, preservando a expansão 0138, o histórico e todas as contas existentes.
3. Com autorização operacional separada, preservar o endereço canônico do proprietário, comprovar a rota HTTPS escolhida e configurar Turnstile, SMTP, recuperação e retenção. Reaproveitar os recibos aceitos para as demais dependências da abertura. Confirmar o próprio endereço do proprietário com mais de um tenant em ambiente sintético antes de admitir tráfego público.
4. Após revisão do inventário e autorização específica, executar a prova sintética mínima, fechar o cadastro após a prova e pedir aceite explícito do estado para abertura geral. Nenhum deploy, cadastro, DNS, segredo ou dado de produção foi alterado por esta change durante a implementação local.

## Revalidação após o ingresso wildcard

Produção no schema 20261213_0138. O banco mantém o cadastro desativado e o runtime retorna bloqueio de release. A vinculação canônica do proprietário está pronta. O wildcard, TLS e isolamento foram verificados com tenant sintético, posteriormente suspenso, conforme a change de ingresso e o PR #559.

A API informa SMTP configurado. A origem do cadastro continua indefinida para o runtime, sem origem HTTPS adicional configurada. As flags de liberação, Turnstile, OTP por e-mail, recuperação de fotógrafo e retenção estão desligadas. O SMTP configurado ainda requer comprovação de entrega e recuperação em ensaio autorizado. A próxima verificação de configuração deve manter o singleton fechado e usar a origem pública do portal com as configurações correspondentes de Turnstile.

A restauração seletiva protegida 3.7c e a recuperação de mídia fria operacional 8.3 continuam pendentes de recibo aceito. Reutilizar as provas de publicação e ingresso sem reconstruir a VM. Preservar a VM e as evidências.

### Pré-configuração do portal e canais

A API e o worker geral estão saudáveis e usam snapshots Compose distintos, de operações anteriores. O checkout do Oracle não tem o arquivo .env esperado pelo Compose canônico. As chaves Turnstile do portal estão ausentes do runtime. Configurar a origem adicional exata https://pickyourpic.com.br e vincular o Turnstile a pickyourpic.com.br, usando credenciais provisionadas por canal seguro. Manter o singleton desativado durante a troca e verificar HTTP 404 no endpoint de configuração antes e depois. Preservar os snapshots ativos, os mounts, o hostname do proprietário e a versão 0138. Usar o inventário do publicador protegido para preparar a troca da configuração da API e verificar separadamente o processo que executa a retenção. Os testes de e-mail devem usar somente um destinatário de ensaio autorizado e manter o cadastro geral fechado.

### Custódia do Turnstile

O painel Cloudflare confirmou o widget do cadastro para pickyourpic.com.br, modo Managed e sem Pre-clearance. O proprietário guardou a chave no Bitwarden e a transferiu ao Oracle por SSH interativo com entrada oculta. A verificação no Oracle confirmou arquivo regular, proprietário root, modo 0600 e formato esperado, sem registrar seu conteúdo. O controle global permanece desativado no banco. O segredo está em custódia operacional e a integração com a API ainda depende da troca protegida da configuração.

O inventário da configuração foi implementado para a topologia publicada da revisão 15f4024c. A inspeção do Oracle confirmou as redes e os aliases em uso. Cinco testes locais cobriram a projeção da configuração, a recusa por deriva e a ausência de segredos no recibo. Ainda falta ligar a projeção aos efeitos protegidos, incluindo parada controlada do worker, preparação da API e reversão do roteamento.

O supervisor conferiu o fingerprint antes de preparar a API e manteve a verificação de cadastro fechado durante o fluxo. Cinco testes simulados cobriram sucesso, recusa por fingerprint e reversão após falha na troca do worker, na verificação da retenção e na mudança da rota da API. A ligação das operações do supervisor ao Docker e ao canal protegido continua pendente.

A leitura diagnóstica no Oracle validou o coletor e emitiu o fingerprint d4971806eecc3418350466798158e9ce83951f65f5b99dddbd494eebbf5368a5 para API, proxy e worker. O portal e a Markina retornaram 200, e a configuração pública retornou 404. O workflow protegido de inventário foi preparado; o recibo dessa leitura é diagnóstico, sem autorização para efeitos.

O adaptador do Oracle liga o supervisor ao lock de produção, ao journal exclusivo, à preparação privada da API e à troca por ID do worker geral. O executor exige provedores explícitos para as verificações privadas de cadastro e retenção e para a troca reversível da rota. O workflow de aplicação continua pendente até conectar esses provedores.

A prova de retenção executa a função real na imagem do worker usando SQLite em memória. Duas candidaturas sintéticas verificam a exclusão de uma candidatura não verificada após 30 dias e a preservação de uma candidatura recente. O executor exige a flag e a saúde do worker. A prova local passou e a execução do mesmo recibo no worker candidato ainda é necessária.

O primeiro cadastro real retornou HTTP 404 antes de emitir OTP. Logs de acesso sanitizados mostraram PUT do controle com HTTP 200 na API nova e POST do portal com HTTP 404 na API antiga. O arquivo /data/nginx/custom/server_dead.conf do NPM encaminha o domínio raiz para markina-homolog-nginx, enquanto Markina e wildcard apontam para o proxy da API de cadastro. O reparo deve usar revisão exata desse arquivo, prova de encaminhamento e reversão com cadastro fechado.
