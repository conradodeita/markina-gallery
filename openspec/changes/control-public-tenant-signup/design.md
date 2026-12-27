# Design

## Context

`backend/app/photographer_signup.py` aplica `local_proof_gate` no roteador inteiro, inclusive à solicitação de link de recuperação. O fluxo de ingresso já verifica e-mail, define senha e provisiona tenant, administrador, vínculo próprio, carteira finita sem saldo, sessão e auditoria em uma transação. O card **Funcionalidades** usa `FeaturesPanel` e a API `/api/admin/settings/facial-photo-options` para preferências de cada tenant. O console global já tem autorização de proprietário, reautenticação com senha/TOTP, revalidação antes do commit e auditoria.

## Goals / Non-Goals

- Entregar ao proprietário um controle de escopo plataforma, com estado persistido e fechamento efetivo no backend.
- Manter os contratos existentes de ingresso, login, recuperação, permissões, carteira e configuração de galerias. Usar os mesmos fluxos para comprovar a operação de um novo tenant.
- Reaproveitar as evidências ainda válidas do piloto e dos ensaios de recuperação e release. Manter os pré-requisitos operacionais das changes aprovadas.

## Decisions

### Configuração global e interface

- Adicionar um panel no card **Funcionalidades** com formulário próprio e acesso derivado de `useConsoleAccess`. Usar `GET` e `PUT` em `/api/admin/platform/console/tenant-signup`, protegidos por `platform_console.authorized`, sessões de escopo plataforma e `Cache-Control: private, no-store`. Permissões de operador de instalação e de administrador de tenant seguem seus contratos atuais. A API aplica a autorização independentemente do que a interface exibe.
- Persistir um registro de escopo plataforma com chave fixa e controle de unicidade por constraint. A migration inicializa o valor fechado. A leitura trata ausência da linha, schema incompatível ou erro de acesso como portal fechado. Uma ausência inesperada na API administrativa gera erro sanitizado e impede alteração até a infraestrutura ser corrigida.
- Classificar o controle como configuração global preservada nas rotinas de limpeza e reset de homologação. O inventário de recuperação seletiva reconhece essa relação como global e não a inclui em operações de um tenant.
- Mostrar a seleção salva, a disponibilidade efetiva e o motivo categorizado de impedimento ao proprietário. O formulário usa o padrão existente de confirmação de senha/TOTP, descarte dos fatores após submissão e feedback acessível sobre gravação. A abertura depende de prontidão. Quando o portal está indisponível por configuração de provedor, o proprietário ainda pode salvar o fechamento.
- No `PUT`, reaproveitar validação de origem, limites de reautenticação, `reauthenticate_console_owner`, `revalidate_owner_before_commit` e o modelo `PlatformAdminEvent`. A gravação serializa alterações globais e registra uma única mudança efetiva por transação. Consultas e respostas da API retornam o valor gravado e motivos operacionais sanitizados.

### Entrada pública, recuperação e concorrência

- O gate de provas continua exclusivo de `development` e `test`. O caminho produtivo usa uma autorização explícita de implantação, `PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED`, desligada por padrão, e restringe o cadastro ao ingresso HTTPS canônico aprovado. Exigir que o hostname exato do Turnstile esteja entre as origens HTTPS aprovadas pelo runtime. O host do cadastro pode ser uma origem adicional explícita, preservando a origem principal do proprietário. O TLS é comprovado na borda antes de habilitar o ingresso. Preservar validação de origem nas operações públicas de escrita e os cookies host-only existentes.
- Centralizar a prontidão da solicitação pública usando as verificações configuracionais existentes de Turnstile e envio OTP/SMTP, além de retenção ativa e prontidão da recuperação de e-mail. A configuração produz estado efetivo para o portal e para o proprietário. A verificação externa do desafio continua no início do cadastro. A recuperação e a entrega SMTP real são confirmadas no ensaio operacional, sem chamadas externas de diagnóstico a cada consulta do checkbox.
- Exigir endereço canônico explícito e ativo para o tenant do proprietário. A leitura de produção confirmou resolução pelo fallback de conta única, que cessa com um segundo tenant ativo. O ingresso fica fechado até preservar as rotas públicas do proprietário com o vínculo canônico.
- Proteger `GET /config`, início, confirmação de e-mail, `GET /setup` e conclusão. Nas escritas do ingresso, reler a linha de controle com lock compartilhado PostgreSQL na mesma transação da alteração. Manter ordem consistente com a linha de controle antes dos locks de identidade/candidatura. O `PUT` usa lock exclusivo nessa linha. A validação externa de Turnstile fica antes da aquisição do lock. Quem confirmar primeiro define a ordem observável. Uma conclusão que perde a corrida para o fechamento reverte qualquer alteração e fica sem tenant ou sessão.
- O fechamento preserva os prazos originais de código e setup e a retenção. O cancelamento canônico usa o mesmo cookie restrito e a mesma validação de origem para limpar material temporário. A reabertura só admite credenciais de setup ou códigos ainda válidos pelo comportamento existente. Um envio já enfileirado antes do fechamento segue o contrato atual de expiração da outbox.
- Usar `PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED`, desligada por padrão, para liberar de forma independente o `POST /recovery/email-link` já aprovado em `add-photographer-signup-portal`. Reutilizar as origens canônicas aprovadas para os acessos públicos de recuperação, a verificação de canal de e-mail pronto em produção, os limites e a resposta neutra. Preservar elegibilidade, token opaco de uso único, condição de TOTP ou código de recuperação, ausência de sessão após redefinição e revogação de sessões conforme o contrato já implementado. A decisão do checkbox afeta somente o ingresso.

### Evidência e publicação

- Reutilizar `add-small-multi-photographer-pilot/tasks.md` 7.2 e 8.2c para regressões de multitenancy, carteira, isolamento e upload. Usar `add-photographer-signup-portal/validation.md` para aproveitar a prova local de OTP, Turnstile, expiração, retenção e recuperação, registrando os casos pulados. Reaproveitar evidências de ensaios de release que cubram o contrato, a revisão e as condições aplicáveis.
- Reconciliar a evidência de pré-tenants R14 em `add-small-multi-photographer-pilot/tasks.md` 8.3 e a prontidão em `add-photographer-signup-portal/tasks.md` 5.1–5.3. Verificar recibos por ambiente, alvo, contrato, SHA/schema e prova executada. Para ingresso e DNS/TLS, conferir a rota canônica do portal e as evidências de `enable-tenant-subdomain-ingress`. Para recuperação externa, conferir Workspace, backup/cópia, readback/restauração e arquivo frio de mídia sintética do proprietário, além da restauração seletiva do tenant no gate comercial aplicável. Marcar somente o que a evidência cobre.
- Usar a CI obrigatória do SHA integrado e, quando autorizada, uma janela protegida para as provas operacionais faltantes. Publicar com o checkbox fechado. Após comprovar prontidão e obter aprovação de abertura, usar conta sintética para validar OTP real, criação e login no tenant, acesso às Configurações, recuperação e fechamento. Conferir saúde das rotas existentes. Registrar resultado, riscos observados e elegibilidade para a abertura de uso geral.

## Risks / Trade-offs

- Falhas de leitura, divergência de host e preparação incompleta mantêm a API fechada. A interface distingue o valor desejado do estado efetivo para o proprietário.
- O encerramento pode aguardar a transação local de um cadastro já em andamento. A transação de cadastro mantém a confirmação e os efeitos juntos. O timeout usa o padrão limitado do serviço e a interface só confirma o fechamento após o commit.
- A migration aditiva deve manter a imagem anterior compatível. Em caso de regressão, o procedimento protegido fecha o ingresso e restaura o serviço com o plano de rollback aprovado, preservando o estado e as contas já criadas.

### Integração protegida da chave

A API SHALL aceitar a chave do Turnstile por arquivo privado montado somente para leitura. O valor MUST permanecer fora dos metadados de ambiente do Docker. Preservar a variável legada para as instalações existentes e recusar configuração ambígua ao informar ambos os canais. Validar o artefato antes da troca, preservar a API anterior e confirmar que o controle global permanece fechado.

## Configuração da API publicada e do worker geral

A liberação operacional SHALL alterar exclusivamente as quatro flags operacionais da API e a flag de retenção do worker geral. O preparo SHALL recusar entradas duplicadas dessas flags. As demais entradas e as identidades dos serviços MUST ser preservadas. A troca SHALL verificar a retenção com o cadastro ainda fechado antes de habilitar o controle do proprietário.

O inventário da troca SHALL vincular os contêineres ativos da API, do proxy e do worker ao fingerprint. O proxy SHALL permanecer disponível e manter seus binds e redes. O modelo da troca SHALL preservar as imagens, a montagem privada do Turnstile e os aliases em uso. A atualização do worker SHALL impedir sobreposição do consumo da fila.

O supervisor SHALL conferir o fingerprint e o cadastro fechado antes de qualquer efeito. O worker e a execução da retenção SHALL ser verificados antes da transferência da rota pública. Se a transferência ou a validação falhar, o supervisor SHALL restaurar a rota e o worker em ordem inversa, inclusive quando uma operação retornar resultado ambíguo. A restauração SHALL preservar os registros dos candidatos.

O corpo de criação SHALL preservar o HostConfig e os IDs das redes. A API de prova SHALL receber alias privado distinto do serviço ativo. O modelo do worker SHALL preservar os aliases operacionais e só poderá ser iniciado após a parada confirmada do original. Endereçamento estático e opções de rede não revisadas SHALL recusar a preparação.

O adaptador do worker SHALL criar a substituição parada e registrar seu ID antes de drenar a instância original. A promoção SHALL conferir a parada da origem antes de transferir o nome operacional e iniciar a substituição. Na reversão, SHALL parar a substituição antes de restaurar o nome e a execução da origem.

O inventário protegido SHALL executar a leitura na revisão verificada pela CI do canal e emitir somente o fingerprint, as identidades dos serviços e as sondas HTTP. O inventário SHALL recusar o estado em que a configuração pública do cadastro esteja acessível.

A preparação da API SHALL criar e iniciar somente o candidato de alias privado, verificar o ID da imagem, o ambiente, a rede e a montagem privada do Turnstile. A candidata SHALL responder às sondas privadas de saúde e de cadastro fechado antes de ficar elegível para a troca de rota.

A configuração candidata do proxy SHALL partir do bundle publicado e aprovado. Apenas as duas diretivas de upstream da API SHALL mudar. O bundle publicado SHALL permanecer íntegro para reversão.

A troca do ingresso SHALL partir do proxy atualmente publicado. A configuração wildcard SHALL corresponder ao hash operacional revisado, e a atualização SHALL substituir apenas os dois upstreams associados ao proxy da Markina.

O novo corte SHALL reutilizar a API administrativa do NPM para o host 3 e restringir as escritas aos aliases atual e candidato desta operação. A alteração do wildcard SHALL validar o arquivo publicado e restaurá-lo antes de reverter o host gerenciado.

O executor prepara o novo proxy com um diretório exclusivo, arquivos montados somente leitura e alias privado próprio. Antes da disponibilidade para a troca, SHALL confirmar a configuração com nginx -t e validar o encaminhamento à API candidata. Nenhuma configuração do proxy original é regravada.

O workflow de aplicação SHALL exigir CI verde na main, revisão do ambiente production, fingerprint aprovado e token temporário do NPM. O executor SHALL conferir a leitura autenticada da rota antes de criar candidatos ou registrar efeitos.

## Rota do portal no domínio raiz

A configuração operacional SHALL vincular a rota de cadastro no domínio raiz ao mesmo proxy que atende a API de cadastro da Markina. O reparo SHALL alterar apenas a variável pyp_signup_upstream no arquivo server_dead.conf revisado. As regras de seleção por hostname e os demais encaminhamentos SHALL ser preservados. A verificação SHALL distinguir qual API atende a rota pública mesmo quando o cadastro permanece fechado.

Após o reload gracioso, a sonda SHALL confirmar o destino por até 25 segundos antes de decidir pela reversão. Uma resposta diferente de HTTP 404 no endpoint de cadastro durante a verificação SHALL provocar reversão imediata. Cada tentativa autorizada SHALL preservar o journal anterior.
