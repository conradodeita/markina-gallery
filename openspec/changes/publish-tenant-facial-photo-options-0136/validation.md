# Evidências da preparação

## Correção local e recuperação inventariada — 10/12/2026

Teste novo usa a projeção real do inventário e a revalidação real dos candidatos, substituindo somente efeitos de host. Antes da correção, publish recusou após backup com changed_fields=[peers, peers_count], antes da migration. Depois: sequência completa com uma expansão e ativação apenas de API/web; alteração de imagem, nome, marcador, configuração, redes ou execução do candidato recusa antes da migration; worker facial alterado e candidato adicional continuam recusados. Não foi alterado fingerprint, produto, migration, módulos faciais, modelos ou dependências.

Validação local: 32 testes Linux/Python 3.10 ARM64 (execute, inventory, diagnostics, oneoff, recovery, host, approval) e 14 testes Windows/Python 3.12 (contract, artifacts, attempt_tags), todos aprovados. Os oito testes de execute passaram novamente após ajustes de lint. `ci_local.py --base origin/main` aprovado: 45 contratos CI, Ruff dos módulos alterados, lint frontend com zero erros/32 avisos preexistentes e OpenSpec strict. Testes de produto/build anteriores permanecem reutilizáveis enquanto fontes/deps de API/web não mudarem; CI do SHA novo exigida. Ensaio sintético não comprova aceite autenticado de produção.

Inventário `48541370886` concluiu com recovery_inventory_verified, revisão production aprovada por conradodeita, fingerprint `ccfa4266255ee9ba2fe76050d81969c28c4f9346acdc2bdbc7abaace464748c4`. Schema 0135, migration_success=false, zero tenants restritos e nenhum transitório. Estados/configurações de API/web coincidem com `48539584345`; inventariador confere imagens/redes e o mesmo digest dos peers. Dois candidatos parados identificados exatamente; detalhes/impacto em recovery-plan.md.

Proprietário autorizou essa recuperação neste chat. Encaminhada [recuperação 48543101310](https://github.com/conradodeita/markina-gallery/actions/runs/48543101310), main/suporte `3ed3b3d1994f6dade74855ce044e07a070059a55`, operation recover, release `f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`, approval `ccfa4266255ee9ba2fe76050d81969c28c4f9346acdc2bdbc7abaace464748c4`. Despacho não comprova recuperação. A revisão production não será autoaprovada.

Bloqueio delimitado em fonte: `tenant_facial_photo_0136_host.read_manifest` lê somente PRODUCT.json e exige support igual; prepare exige ausência de manifesto. Uma main nova recusará o manifesto existente, mesmo após fechar o journal. Não modificar/apagar/adotar o artefato remoto nem afrouxar o vínculo; resolver seleção/continuidade em desenho revisado antes de outra publicação.

## Primeira publicação recusada — 10/12/2026

[Publicação 48540628316](https://github.com/conradodeita/markina-gallery/actions/runs/48540628316) terminou failure às 12:00:33 UTC; execute começou às 11:58:04 UTC após revisão aprovada pelo proprietário. Diagnóstico: inventory_check=revalidation, changed_fields=[peers, peers_count], expected_hash=`f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`, observed_hash=`1c40a4915e19b6ce7964d861cb5b90a8be73ea062bd6c2bfdaca49c985b1e79d`, recusa `tenant_facial_photo_0136_inventory_changed`. Não houve recibo published_verified.

Código delimitado: a revalidação após o backup em expand não recebe os IDs dos dois candidatos parados criados por publish; assim os conta como peers. Essa conferência antecede a chamada de migration. Regressão e correção serão registradas abaixo; o schema/estado remoto ainda exige prova própria. Leitura pública posterior de `/` e `/api/health` retornou 200, sem comprovar versão/schema/consumidores.

Encaminhado somente o [inventário de recuperação 48541370886](https://github.com/conradodeita/markina-gallery/actions/runs/48541370886), ref main/SHA `3ed3b3d1994f6dade74855ce044e07a070059a55`, release `f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`, approval none. Verify aprovado, execute waiting e revisão production pendente, sem temporizador. Nenhuma recuperação mutável, retry, downgrade, limpeza ou nova integração foi executada. Preservar a main para que o journal do SHA atual continue verificável.

## Publicação autorizada e encaminhada — 10/12/2026

Após apresentação do inventário final e do plano concreto, o proprietário autorizou prosseguir com backup verificado, expansão 0136 e troca somente de API/web, ciente da pausa possível da interface e da preservação dos workers. Main reconferida em `3ed3b3d1994f6dade74855ce044e07a070059a55`; CI push `48532714289`, preparo `48537517680` e inventário `48539584345` continuam concluídos com sucesso.

Encaminhada [publicação protegida 48540628316](https://github.com/conradodeita/markina-gallery/actions/runs/48540628316), `operation=publish`, `release=approval=f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`, SHA `3ed3b3d1994f6dade74855ce044e07a070059a55`. Primeira consulta: queued. A revisão do ambiente protegido permanece separada e não será autoaprovada. Esse despacho não é recibo de publicação; 5.2 permanece pendente até execução e verificações, e a main deve ficar preservada enquanto o gate estiver pendente.

Revisão protegida confirmada via GitHub como approved pelo proprietário `conradodeita` para production; verify passou e execute começou às 11:58:04 UTC de 10/12/2026 (08:58:04 BRT). Acompanhamento iniciado até conclusão/falha, sem automação ou polling de CI. Durante a execução, leitura pública de `/` e `/api/health` retornou 200; isso prova acesso público naquele instante, não versão nova, schema, workers ou sucesso do backup. Nenhuma confirmação de publicação é antecipada sem o recibo final.

## Inventário final aprovado e plano fechado — 10/12/2026

[Inventário 48539584345](https://github.com/conradodeita/markina-gallery/actions/runs/48539584345) confirmado completed/success no SHA `3ed3b3d1994f6dade74855ce044e07a070059a55`; recibo inventory_verified, fingerprint `f73af155b342185cd386695ea2ca0fa798a9a8eec89b2bc946865cd89d0489cf`, manifesto `16e186b714cd984a51fad9a5b0c60f03123369c5482410b1eb9940b50aa94596` presente. Imagens atuais de API/web coincidem com os candidatos preparados; legadas também presentes e preservadas. O coletor repetiu as provas dos candidatos e revalidou sua observação sem drift.

Runtime saudável no schema 0135; mesmas identidades/configurações de API/web, backup e redes; 91 peers com hash estável `f23b87a7068fb9a824e1efabd2eb58f20a3349d1da66d81f07717e89a2fa5b15`. Amostra com 11 jobs queued, nenhum processing, zero esperas no tenant e 113.000.538.112 bytes livres. Main reconferida e sem avanço.

Task 5.1 concluída: `publication-plan.md` apresenta imagens/provas/fingerprint exatos, schema, entrada, backup a executar/verificar antes do DDL, limites de lock/statement e parada/saúde, pausa sintética medida (3,920 s) distinguida da duração real de produção ainda desconhecida e estratégia condicionada de recuperação. Nenhum writer/worker foi parado nesta preparação; migration e troca ainda não executadas. Somente a autorização explícita de publicação e o gate protegido bloqueiam 5.2. Checkpoint documental local mantém o SHA aprovado; não sincronizar/arquivar antes de publicação/aceite.

## Preparo isolado concluído — 10/12/2026

[Preparo 48537517680](https://github.com/conradodeita/markina-gallery/actions/runs/48537517680) confirmado `completed/success`, título/inputs e SHA `3ed3b3d1994f6dade74855ce044e07a070059a55` exatos. Execute entre 11:40:12 e 11:43:14 UTC, com fases até completed e recibo prepared_verified. Manifesto `16e186b714cd984a51fad9a5b0c60f03123369c5482410b1eb9940b50aa94596`, produto `a5afe4a7c166844be395d167cbe0c8aa18c974d7`.

API candidata `sha256:0a3ed381181296f667e2206962c7486ce152d3ae3cb828e2862c8172420d3798`, prova `18a12c4d3b5d965c3d09d4c516ab6f1995478fa3771eb41e4ef18ad8767a017c`. Web candidata `sha256:126ebf61bfd4c9894ce329301791011c278f004891a83e43d3773989401a5230`, prova `08bab777d4b73acd99750cf90fd6ed8be69be7e120561bf25dea33677a15bfe9`. A revalidação após o build passou antes de escrever o manifesto; nenhuma imagem foi ativada e schema não mudou. Imagens legadas permanecem fora da troca.

Main novamente conferida e sem avanço. Encaminhado somente o [inventário final 48539584345](https://github.com/conradodeita/markina-gallery/actions/runs/48539584345), operation inventory, release/approval none, para reconferir o par preparado e emitir fingerprint próprio. Plano de publicação em `publication-plan.md`, ainda sem fingerprint final e sem autorização de execução. Não confundir sucesso do preparo com publicação ou prova de busca real.

Consulta confirmou verify com sucesso, execute em waiting e deployment pendente no environment production, sem temporizador. O job remoto do inventário final ainda não começou. OpenSpec strict aprovado para a documentação; checkpoint local preserva a main/SHA e as provas dos candidatos.

## Inventário atual verificado — 10/12/2026

[Inventário 48537023467](https://github.com/conradodeita/markina-gallery/actions/runs/48537023467) confirmado `completed/success`, SHA `3ed3b3d1994f6dade74855ce044e07a070059a55`, título `Tenant facial photo 0136 inventory none none`. Recibo `inventory_verified`, fingerprint `e55756c4ac182adf8199e6a51c3741d0840a7c953289cddbbfabb0526f7428d4`. API/web e schema/backup preservados; hash dos 91 peers igual ao inventário anterior. Referências atuais de API/web ausentes, legadas presentes, manifesto ausente. Amostra: 11 jobs queued, nenhum processing, zero esperas no tenant e 113.097.588.736 bytes livres. Main reconferida sem avanço.

Plano atualizado em `production-preparation.md` para preparar candidatos separados no escopo já autorizado, com o fingerprint atual e revisão protegida obrigatória. Sem reuso/admissão das imagens parciais e sem alegar resolução da mudança histórica de peers. Migration/troca continuam fora desta autorização; 5.1 permanece pendente até concluir e conferir as provas do preparo.

Encaminhada [execução de preparo 48537517680](https://github.com/conradodeita/markina-gallery/actions/runs/48537517680), SHA `3ed3b3d1994f6dade74855ce044e07a070059a55`, `release=approval=e55756c4ac182adf8199e6a51c3741d0840a7c953289cddbbfabb0526f7428d4`. Consulta posterior confirmou título/inputs exatos, verify com sucesso, execute em waiting e deployment pendente no environment production, sem temporizador. O job remoto não começou até essa conferência. Checkpoint somente local para não invalidar main/SHA do gate pendente.

## Correção de referências integrada e inventário atualizado — 10/12/2026

- [PR #544](https://github.com/conradodeita/markina-gallery/pull/544) integrado em `3ed3b3d1994f6dade74855ce044e07a070059a55` após continuidade solicitada pelo proprietário; árvore idêntica ao head `a7d5b764af6a85ad308394903efa96ab64eab8b2` da CI aprovada `48528367847`. [CI push 48532714289](https://github.com/conradodeita/markina-gallery/actions/runs/48532714289) confirmada com `completed/success`, checks aplicáveis aprovados e jobs de publicação `skipped`. Task 7.2 concluída.
- Main reconsultada e sem avanço. Encaminhada somente a operação `inventory`, `release=approval=none`: [execução 48537023467](https://github.com/conradodeita/markina-gallery/actions/runs/48537023467), SHA `3ed3b3d1994f6dade74855ce044e07a070059a55`, título `Tenant facial photo 0136 inventory none none`. Primeira consulta mostrou verify em andamento e execute queued; revisão protegida continua obrigatória antes da etapa remota.
- Nenhum novo preparo, migration, troca de serviços ou limpeza foi iniciado nesta conferência. Preservar main/SHA da execução pendente e manter este checkpoint local; quando o inventário concluir, conferir referências atuais/legadas e fingerprint antes de avaliar nova tentativa. CI verde do suporte não declara o preparo concluído nem explica retroativamente a mudança dos peers.

## Inventário diagnóstico aprovado — 10/12/2026

[Execução 48526751686](https://github.com/conradodeita/markina-gallery/actions/runs/48526751686) `completed/success` em `73d84568d9790835f5ecb9ef8e4ff1d28eb71455`; recibo inventory_verified, fingerprint `343c59050eeaa6bc1f6343f7d3b80f37fbe23c10905bc0209b4f98b28db7a9fe`. Main reconsultada e mantida nesse SHA. Schema 0135, 91 peers, zero esperas no tenant, 113.099.128.832 bytes livres e 12 jobs queued, sem processing na amostra. Defaults/estado funcional não foram escritos.

API/web: mesmos IDs, imagens, configuração, estado e redes do inventário `48459055876`; backup e schema também coincidem. Além do suporte atualizado, o único campo de plano divergente é o hash dos peers (`0320d629…` antes, `f23b87a7…` agora). Isso não identifica qual peer/atributo mudou nem comprova que a mudança ocorreu exatamente durante o preparo anterior; não inferir falso positivo.

As tags legadas existem: API `sha256:f8d00ae62d449fe85a0221e4d2be661f19045a81878f8018d8658ff3bc61e3c1`, web `sha256:711c935414d5d68a05d671bc399cf42d319e6cf5d19c9db8c1ea585d75111a37`. Manifesto ausente; imagens não correspondem às imagens ativas do par. Presença não prova compatibilidade nem autoriza reuso. A repetição do código atual encontraria `candidate_tag_occupied`; antes disso, ele ainda poderia compilar por checar ocupação tarde. Tasks 7.1/7.2 corrigem somente referências e ordem dessa checagem, mantendo todos os artefatos e a igualdade do inventário. Nenhum novo preparo ou mutação remota foi executado nesta conferência.

### Regressão e correção das referências — task 7.1

- Antes da correção, o teste de vaga ocupada falhou por alcançar o probe da API antes da checagem (duas falhas reportadas pela mesma regressão). Depois da correção, três testes de tentativa passaram: API ou web ocupadas impedem qualquer probe, compilação, inspeção/marcação de base ou build; nova revisão tem referências distintas e preserva imagens antigas; identidade inválida/erro de daemon não viram vaga livre.
- Referências agora fixam produto e SHA de suporte completos, com checagem antecipada dos dois papéis e repetição da checagem imediatamente antes de cada build. O inventário observa referências legadas e atuais separadamente. Nenhuma imagem é sobrescrita, adotada ou apagada pelo ajuste; manifesto continua fixando IDs/provas/SHA, com fingerprint e guardas inalterados.
- Validação focada: 14 testes Windows de tentativa/artefatos/fonte aprovados em 6,73 s; 32 testes Python 3.10/Linux de tentativa/diagnóstico/host/inventário/aprovação/one-shot/sequência/recuperação aprovados em 4,95 s. Três testes de tentativa aparecem nos dois conjuntos; total distinto: 43. `scripts/ci_local.py --base origin/main` aprovado, incluindo 45 contratos rápidos de CI, Ruff, lint frontend (zero erros e 32 avisos anteriores) e OpenSpec strict.
- Diff de produto vazio em `backend`, `frontend`, `docker` e `.github`; nenhuma migration, dependência ou fluxo facial alterado. Mantida reutilização das provas anteriores do produto; a CI do novo suporte será confirmada separadamente. Checkpoints documentais locais desta mesma change acompanham o PR. Reuso de leitura de presença de imagem extraído apenas no publicador atual, sem alterar executores históricos; nenhuma limpeza funcional adicional necessária.
- Nenhum retry remoto ou nova autorização de troca foi presumido. Após revisão/CI/merge será necessário inventário do novo SHA e aprovação concreta do fingerprint para preparar candidatos separados. O ajuste de referências não declara resolvida a divergência histórica dos peers.

## Integração do diagnóstico e inventário protegido — 10/12/2026

- [PR #543](https://github.com/conradodeita/markina-gallery/pull/543) integrado após pedido de prosseguimento do proprietário em `73d84568d9790835f5ecb9ef8e4ff1d28eb71455`, com árvore idêntica ao head `eaca90b2e84bd864a950d2fca49d2ef9f838e8b2` aprovado na CI `48462410059`. [CI push 48520418727](https://github.com/conradodeita/markina-gallery/actions/runs/48520418727) confirmada como `completed/success`; todos os checks aplicáveis passaram e jobs de publicação ficaram `skipped`. Task 6.2 concluída.
- Main reconsultada e mantida no SHA integrado. Encaminhada exclusivamente a operação manual `inventory`, `release=approval=none`: [execução 48526751686](https://github.com/conradodeita/markina-gallery/actions/runs/48526751686), título `Tenant facial photo 0136 inventory none none`, SHA `73d84568d9790835f5ecb9ef8e4ff1d28eb71455`.
- GitHub confirmou verify com sucesso, execute em waiting, deployment pendente no environment production, sem temporizador e sem aprovação registrada. O job remoto não começou até essa conferência. Nenhum retry de prepare, migration, troca de serviço ou limpeza foi executado.
- Manter este checkpoint somente local enquanto o gate estiver pendente, preservando main/SHA exatos da execução. Após revisão humana, conferir o novo recibo e o estado das tags dos candidatos, sem confundir presença com compatibilidade ou adotar fingerprint divergente automaticamente.

## Falha do preparo e diagnóstico local — 10/12/2026

- [Preparo 48460572148](https://github.com/conradodeita/markina-gallery/actions/runs/48460572148): `completed/failure`, SHA `2bb20ac7b80abac48c57e440a5358c9615f26185`, tentativa única. Verify passou; execute, após revisão do proprietário, começou às 02:58:40 UTC e recusou às 03:01:44 UTC (23:58:40 de 09/12 → 00:01:44 de 10/12 BRT) com `tenant_facial_photo_0136_inventory_changed`.
- O motivo é emitido tanto na comparação das duas amostras do coletor quanto na revalidação do plano após o build. O recibo não registra essa fronteira nem os campos alterados. Não é possível inferir qual serviço/estado mudou, nem se candidatos parciais foram criados. A operação prepare não tem chamadas de migration ou parada/troca de serviços. O estado atual de produção não foi reconsultado; não equiparar essa delimitação a nova prova de saúde.
- Três regressões sintéticas falharam antes da correção (uma falha e dois erros por ausência de diagnóstico). Após a correção: 28 testes Linux de diagnóstico/host/inventário/aprovação/one-shot/sequência/recuperação passaram em 0,55 s; 11 testes de contrato/artefatos passaram no Windows em 8,33 s. Cobrem recusa de drift real, comparação exata sem mutação do plano, campos privados ausentes dos logs, fronteiras antes/depois de build e ausência de escrita do manifesto após recusa, além de leitura exclusiva das tags esperadas sem adoção/limpeza/retry. Erro de daemon e identidade inválida continuam recusados.
- Marcadores fixos de fase e diferenças minimizadas acrescentados somente ao suporte 0136. Hash/fingerprint e igualdade do plano não foram afrouxados. O inventário informa presença das tags exatas e se há manifesto, sem declarar compatibilidade/prova dos candidatos a partir dessa presença.
- Nova evidência remota permanece necessária para determinar a origem da divergência e os efeitos do preparo parcial. Não houve retry, despacho remoto, migration, troca ou limpeza nesta investigação. A autorização anterior de preparo é preservada, mas nenhum fingerprint/estado divergente será adotado automaticamente. Main reconsultada e sem avanço desde a execução.
- Verificação final: 29 testes de suporte em Python 3.10/Linux passaram em 5,18 s; os 11 contratos de artefatos/fonte no Windows passaram em 8,33 s. `scripts/ci_local.py --base origin/main` aprovado, com 45 contratos rápidos de CI, Ruff dos módulos alterados e backend completo, lint frontend sem erros (32 avisos anteriores) e OpenSpec strict. Validações de produto e migration reaproveitam a CI push aprovada de `2bb20ac7`: fontes/dependências/schema SQL/Dockerfiles e workflows não foram alterados. Nenhuma oportunidade de remoção funcional foi identificada; manutenção restrita às duas fronteiras de comparação já existentes.
- Continuidade: branch `codex/fix-facial-photo-0136-preflight` contém os checkpoints documentais locais anteriores e esta correção focada. Próximo gate é a CI do PR de diagnóstico e sua revisão de merge; depois será necessário inventário protegido com o diagnóstico para explicar a recusa. Não afirmar que o preparo ou o drift remoto foram corrigidos apenas porque os testes passaram.

## Preparo autorizado e aguardando revisão protegida

O proprietário autorizou expressamente somente o preparo após revisar o inventário e o plano. Main novamente conferida em `2bb20ac7b80abac48c57e440a5358c9615f26185`, sem avanço. Encaminhada [execução 48460572148](https://github.com/conradodeita/markina-gallery/actions/runs/48460572148), `operation=prepare`, `release=approval=d3e9ac134c19fcc251dbd208e158f6598252aa50a5186a40d5aa49a2672a4d0a`. A consulta confirmou título e SHA exatos, verify com sucesso e execute em waiting, com deployment pendente para production e sem temporizador. A revisão técnica protegida continua dependendo do proprietário no GitHub; o job remoto ainda não começou. Migration, troca e recuperação permanecem fora desta autorização, e a task 5.1 segue pendente até os candidatos/provas serem conferidos.

## Inventário concluído e próximo gate de preparo

[Inventário 48459055876](https://github.com/conradodeita/markina-gallery/actions/runs/48459055876) confirmado como `completed/success`, título `Tenant facial photo 0136 inventory none none`, SHA `2bb20ac7b80abac48c57e440a5358c9615f26185`. Ambos os jobs passaram e o recibo retornou `inventory_verified`, fingerprint `d3e9ac134c19fcc251dbd208e158f6598252aa50a5186a40d5aa49a2672a4d0a`. Schema 0135, imagem web conforme o pin, runtime exigido saudável, 91 peers preservados no plano, 1 job facial em processamento, 33 queued, zero esperas no tenant e 113.968.881.664 bytes livres. Contagens agregadas não distinguem buscas de indexação/cleanup nem comprovam latência das consultas reais.

Main reconsultada e mantida no SHA aprovado. Plano concreto em `production-preparation.md`. A próxima operação é `prepare` somente após autorização específica; não despachada nesta conferência. Task 5.1 permanece pendente até preparo e provas das imagens efetivas, e 5.2 continua sem autorização. O checkpoint a seguir registra o estado anterior, quando a revisão do inventário ainda estava pendente.

## Integração e gate do inventário — 09/12/2026

- [PR #542](https://github.com/conradodeita/markina-gallery/pull/542) integrado após pedido de prosseguimento do proprietário, com head `2d8888d036d27f12a7f57cd7834e750b3e5fb6bf` e merge `2bb20ac7b80abac48c57e440a5358c9615f26185`. A árvore do merge corresponde ao head aprovado; fontes do produto permanecem iguais às da main anterior.
- [CI push 48454777487](https://github.com/conradodeita/markina-gallery/actions/runs/48454777487) concluída com `success` no SHA integrado; todos os checks aplicáveis passaram e os jobs de publicação ficaram `skipped`. Main reconsultada por fetch e sem avanço no início da etapa seguinte. Task 4.2 concluída.
- Após novo pedido de prosseguimento, encaminhada exclusivamente a operação manual `inventory`, com `release=none`, `approval=none`, workflow `tenant-facial-photo-0136-publication.yml`, ref main e SHA `2bb20ac7b80abac48c57e440a5358c9615f26185`: [execução 48459055876](https://github.com/conradodeita/markina-gallery/actions/runs/48459055876).
- Conferência pelo GitHub: título `Tenant facial photo 0136 inventory none none`, job `verify` aprovado, job `execute` em `waiting`, deployment pendente no environment `production`, sem temporizador. A revisão humana protegida ainda não foi feita; o job remoto não começou. Nenhum inventário atual do host foi obtido, e preparo, migration, troca ou recuperação não foram executados.
- Este é um checkpoint documental local. Preservar a main no SHA da execução pendente: a aprovação e o loader conferem a revisão exata. Não enviar/integrar este registro enquanto isso invalidaria uma operação pendente. Após a revisão/execução, atualizar o recibo e prosseguir somente com etapas autorizadas; a operação `prepare` ainda requer decisão própria sobre o inventário real.

## Implementação local autorizada

O proprietário aprovou a proposta neste chat, mantendo a separação de operações no servidor. Task 1.1: três testes unittest passaram em 2,57 s, fixando produto `a5afe4a7`, cadeia 0135 → 0136 e SHA-256 `59c5b20362bbdc043baba5c2cbd79f67e0c5cde80227d02de6a541713cb3c412`. Casos verificam recusa de revisão/conteúdo/SHA inválidos, fonte anterior desconhecida e regressão no módulo facial. Limites inicialmente fixados: lock 250 ms e statement 2 s, ainda sujeitos à prova PostgreSQL e apresentação operacional.

## Compatibilidade e contenção local — tasks 1.2 e 1.3

- PostgreSQL 17.11 em container próprio, imagem local `266d3c257594`, tmpfs, 1 CPU/1 GiB e porta exclusiva `127.0.0.1:15470`; preservados os três containers Evolution preexistentes.
- Três testes reais do executor passaram em 6,11 s: projeção SQL anterior preservada, defaults, recusa de replay, contenção por escritor real (SQLSTATE `55P03`, lock limitado a 250 ms e sessão concorrente utilizável) e rollback das duas colunas/revisão após falha na pós-condição. Statement timeout de 2 s na conexão efetiva.
- Integração facial PostgreSQL: um teste passou em 19,41 s; oito pedidos por região, duas contas, claims persistidos antes do DDL, mesmos consumidores retomando os pedidos após a expansão. Resultados/escopo isolados; o pedido expirado mantém o tratamento existente. Reutiliza processamento, autorização e persistência reais; provedor facial sintético, sem modelos ou dados reais.
- Limitação: cobre fontes do repositório e projeções SQL anteriores, não as imagens efetivas do host. A prova dos runtimes instalados depende da task 5.1. Os tempos locais não demonstram latência ARM nem aceitação operacional.

## Artefatos locais — task 2.1

Cinco testes de contrato passaram em 5,24 s: imagem ARM64 estende camadas da base exata e mantém Config; API preserva todos os módulos fora dos três arquivos revisados, pacotes, modelos e metadados; web conserva versões de Node/Next/React; manifesto recusa produto errado, par incompleto e imagem reutilizada. Preparador nativo usa overlay sem rede na API e build web a partir da imagem Node/OS efetiva, com lockfile fixado, sem alterar serviços ativos. Preparo remoto e provas das imagens reais continuam não executados e sujeitos à task 5.1.

## Inventário local — task 2.2

Quatro testes passaram em Python 3.10/Linux (imagem local, sem rede), em 2,86 s. Conferem fingerprint determinístico, omissão de ambiente privado, detecção de drift de memória do consumidor, recusa de runtime ausente/estrangeiro/não saudável e de coleta incompleta, além da fronteira SQL fixa READ ONLY sem escrita/sinal. Progresso de fila/contagem de espera é observação agregada separada do fingerprint, para não invalidar aprovação apenas porque o worker continuou trabalhando. Nenhuma consulta no host de produção foi feita.

## Gate do workflow — task 2.3

Três testes Python 3.10/Linux passaram em 0,26 s: prepare/publish exigem fingerprint igual ao inventário, recuperação exige fingerprint próprio; o run é manual/main/tentativa única/SHA/título exatos com CI e revisão do proprietário; o workflow não tem trigger push e mantém environment production, lock/serialização compartilhados e SSH estrito. O primeiro ensaio identificou ausência de git na imagem mínima de teste; o teste de aprovação passou a mockar somente essa fronteira externa, cuja implementação real já está coberta pelos testes de contrato executados com git no Windows. Nenhum gate foi afrouxado e nenhum workflow foi despachado.

## Expansão, troca e recuperação — tasks 3.1 a 3.3

- Cinco testes da sequência passaram: backup e inventário antecedem a expansão, schema/backup inválidos impedem DDL, retomada de expansão verificada não reaplica Alembic, ambos os candidatos são preparados antes dos efeitos e falha de saúde mantém 0136 sem rollback automático.
- Três testes de one-shot passaram em Python 3.10/Linux: processo de migration sem mounts/portas no namespace do DB, entrada privada fora do journal, backup inválido retido e resposta perdida após commit sem retry/cleanup automático.
- Docker real local, Python nativo AMD64: dois testes passaram em 21,00 s. Conferiram clonagem com original ativo e configuração preservada; parada SIGTERM cooperativa; renomeação/ativação/saúde; retorno ao mesmo original e retenção do candidato; timeout mantém processo ativo e política de restart original, sem SIGKILL. Ativação e saúde sintéticas: 3,920 s. Esse tempo não estima pausa de produção nem latência ARM.
- O primeiro ensaio Docker usou Python ARM emulado e healthcheck de fixture de 1 s: houve timeout de saúde antes da troca. O log comprovou timeout do próprio probe emulado. Corrigido o harness para imagem nativa local e timeout de probe de 5 s; repetição aprovada, sem alterar a política operacional de saúde/parada ou os runtimes reais. Todos os recursos descartáveis dos ensaios foram removidos por IDs/labels próprios.
- Cinco testes de recuperação passaram: restauração limitada ao par e preservação de 0136, preferência restrita bloqueando antes de efeitos, mudança durante parada graciosa retomando a API nova sem retornar à antiga, drift/identidade desconhecida recusados e descoberta do candidato exato após resposta de criação perdida.
- Integração dos contratos em Linux: 22 testes passaram em 0,59 s, incluindo closure do loader de módulos fixados no SHA e inventário que não escreve estado/prepara imagens/publica. Autorização de produção, imagens efetivas, backup real, smokes autenticados e pausa real continuam não executados e bloqueados nas tasks 5.1/5.2.

## Checkpoint de integração local

- `openspec validate --strict --all --no-interactive`: 238 itens aprovados, zero falhas. Diff revisado e `git diff --cached --check` aprovado, sem segredos/dados/artefatos de ensaio. Próximo gate: CI do suporte na branch de trabalho e revisão do PR; merge e operações remotas não estão autorizados por este checkpoint.

- Após revisão de contenção de recursos, o build web foi isolado em processo transitório limitado (1 CPU/2 GiB, sem swap adicional), mantendo a imagem Node/OS exata; probes limitados a 0,5 CPU/512 MiB. O preparo recusa menos de 8 GiB livres, sem limpar disco. Dez testes de artefatos/contrato passaram em 7,69 s, incluindo a fronteira de CPU/memória, único diretório de build e ausência de portas publicadas. Compilação real sobre imagens efetivas permanece pendente da autorização de preparo da task 5.1.
- PostgreSQL sintético encerrado por SIGTERM e removido após conferir ID completo/nome/label e saída zero. Porta 15470 liberada; restam somente os três containers Evolution preexistentes, com os mesmos IDs. Nenhuma rede de ensaio permaneceu e nenhum volume persistente foi criado.

- Gate pré-push `python scripts/ci_local.py --base origin/main` aprovado: 45 contratos rápidos de CI, Ruff dos módulos alterados e backend completo, lint frontend sem erros (32 avisos preexistentes) e OpenSpec strict. A suíte integral, builds de imagens e Gitleaks do SHA continuam como gates do GitHub Actions.
- Repetição dos contratos de host/inventário/aprovação/one-shot/sequência/recuperação após revisão: 23 testes passaram em Linux em 0,67 s, incluindo recusa de API ativa adicional. Nenhuma fonte do produto foi alterada no fechamento; `git diff --exit-code origin/main -- backend/app backend/migrations frontend docker` passou.

- Repetição final PostgreSQL pelos pontos de entrada da CI: quatro testes passaram em 17,20 s, incluindo os três contratos de migration e a integração facial com oito pedidos em duas contas. As versões/contagens sintéticas foram preservadas.
- Contrato/fonte/artefatos/sequência: 14 testes passaram em 7,52 s após fixar a proveniência da web. O inventário protegido `48156515168` associa a imagem `sha256:eb2dd415e427d784d242445590bca6890cdac5242bd10d43ef99fc3d91925f74` à publicação `48157032539`; `git diff b24e76e0 a663605a -- frontend` não tem alterações. Não é inventário atual do host.
- Ruff direcionado para Python 3.10 aprovado. Não foi identificado código funcional obsoleto elegível para remoção. Reutilizados lock, journal, loader fixado no SHA, autorização do proprietário, cliente Docker, backup e modelagem/peer proofs existentes, sem alterar executores históricos. O contrato de configuração deste canal conserva todas as labels anteriores; normaliza somente a representação já comprovada `OomKillDisable=null/false`.
- Main reconsultada por fetch: continua `a5afe4a7c166844be395d167cbe0c8aa18c974d7`. Fontes de produto, dependências, Dockerfiles e migrations não foram modificados; a CI verde do produto permanece evidência válida. Novos testes operacionais foram ligados ao backend-quality, e contratos PostgreSQL ao shard de backend. A CI do suporte ainda é um gate separado.

## CI pós-merge confirmada

- [PR #541](https://github.com/conradodeita/markina-gallery/pull/541) integrado em `a5afe4a7c166844be395d167cbe0c8aa18c974d7`; main reconsultada por fetch e ainda nessa revisão durante a preparação.
- [CI push 48435334013](https://github.com/conradodeita/markina-gallery/actions/runs/48435334013): `completed/success` para o SHA exato, com quatro shards de backend, agregado, frontend, OpenSpec, Gitleaks, imagens ARM64/AMD64 e demais checks aplicáveis aprovados.
- Log do job `release-scope` confirmou `release_baseline_sha=492c141cd998efc87ebde1ee81ea9101effb4f7c` e `release_scope=protected`. Jobs de publicação `skipped`, sem deploy automático.
- A árvore integrada do produto corresponde ao head aprovado do PR. Nenhuma fonte, teste de produto, dependência ou migration foi alterada nesta proposta; os resultados válidos do produto são reaproveitados sem repetir suítes longas.

## Limites da evidência de produção

- Consultadas as listas de execuções dos workflows existentes. A publicação facial mais recente listada permanece [48330555199](https://github.com/conradodeita/markina-gallery/actions/runs/48330555199); a publicação do worker RawTherapee mais recente listada permanece [48137256189](https://github.com/conradodeita/markina-gallery/actions/runs/48137256189). Ambas constam como `success`.
- O recibo facial versionado registra schema 0135 e as identidades históricas dos serviços. Isso não comprova schema/imagens/filas atuais do host. Nenhum inventário remoto foi despachado, nenhuma sessão de cliente foi usada e nenhum dado biométrico foi processado.

## Escopo desta preparação

Planejamento e implementação local em branch `codex/plan-tenant-facial-photo-options-0136`, no worktree da tarefa. Proposta aceita pelo proprietário após a apresentação dos artefatos. A regra genérica de parada de escritores permanece na spec consolidada; a exceção aprovada está no delta, aguardando publicação/revisão antes da sincronização. As tasks de implementação 1.1 a 3.3 foram validadas localmente. Integração/CI do suporte, inventário/preparo remoto e publicação continuam separados; nenhuma alteração em produção foi executada.

`openspec status --change publish-tenant-facial-photo-options-0136`: quatro artefatos de planejamento completos. `openspec validate publish-tenant-facial-photo-options-0136 --strict`: aprovado. Conteúdo revisado contra a migration aditiva, os dois requisitos consolidados alterados no delta e os recibos históricos; somente os arquivos novos desta proposta fazem parte do diff. A conferência estrutural não representa ensaio de migração/publicação.
