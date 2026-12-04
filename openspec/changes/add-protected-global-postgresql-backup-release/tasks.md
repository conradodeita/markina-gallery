## 12. Transição coordenada autorizada em 01/12/2026

- [x] 12.1 Reconciliar lista exata B1 com a candidata conjunta, preservando base e gate API/web, sem dispatch ou escrita no servidor. Lista de 216 paths explícitos, base ad2e7ec1 mantida, diff completo sem paths externos; decisão substitutiva registrada em proposal/design/specs.
- [x] 12.2 Validar aceitação dos paths aprovados e recusa de arquivo extra/blob adulterado no contrato de manifesto; executar testes dirigidos, OpenSpec, Ruff e revisão de segredos. Módulo de release: 88 passed; gates API/web e workflow inalterados. Evidência em validation.md.
- [x] 12.3 Publicar a candidata de contrato em PR e comprovar CI do SHA final; merge e operação continuam sujeitos a aprovações próprias. PR 474, head f8b21c1e, CI 46788543950 success; merge autorizado autonomamente pelo proprietário em 9e687ef2f518d5ab86274cf7f57a96adf08b1362, CI main 46791816012 success. Operação continua dependente dos gates de 6.4.

## 1. Revisão de arquitetura e escopo (histórico)

- [x] 1.1 Revisar e aprovar a separação entre o release API/web e o canal protegido B1 antes de qualquer implementação; manter o gate atual inalterado até decisão explícita.
  - Evidência: em 29/11/2026 o proprietário autorizou decisões e tasks do roadmap. A decisão documentada em `design.md` mantém B1 em canal protegido próprio, preserva o gate API/web sem ampliar sua allowlist e mantém o bridge apenas para inventário de leitura. Nenhum workflow, código ou gate foi alterado nesta task. OpenSpec estrito e `git diff --check` passaram após o registro.
- [x] 1.2 Fixar uma allowlist de paths exatos para cada unidade W1/B1, sem prefixos genéricos; resolver a sobreposição de `frontend/app/admin/platform/page.tsx` e os arquivos comuns de #458/#460/carteira finita.
  - Evidência: `path-allowlists.md` registra os refs e SHAs exatos remotamente revalidados em 29/11/2026, suas merge-bases e listas sem prefixos genéricos: W1 tem 139 paths após excluir dois compartilhados; B1 tem 64 e é a única unidade autorizada a carregar os dois arquivos da Plataforma. Os insumos #458, #460 e carteira finita compartilham a base `ad2e7ec1`; B1 #443 usa `f3a7f04f`. As bases distintas ficam explícitas e não exigem rebase para enumerar paths. A unidade final ainda terá de nascer do `main` revisado e recalcular paths/blobs, conflitos e gates; isso permanece em 1.3/2.x/3.x. #443, #458 e #460 estavam Draft e nenhum CI foi consultado. A change local de paletas e a migration 0130 ficaram explicitamente fora destas listas. OpenSpec estrito e `git diff --check` passaram após o registro.
- [ ] 1.3 Vincular cada SHA, run de CI, inventário, fingerprint e bundle à mesma unidade; provar recusa de path extra, SHA divergente, CI não verde ou aprovação ausente.

## 2. Unidade web/API de tenants (W1)

- [ ] 2.1 Fechar o pacote de #458/#460 e, se selecionado, carteira finita em um SHA revisável, sem o hunk do painel de backup que depende de B1.
- [ ] 2.2 Atualizar o manifesto API/web somente com paths e blobs exatos revisados; manter rejeição para migrations, Docker/Compose, workers e código de B1.
- [ ] 2.3 Validar compra antes do aceite de Termos, upload condicionado à versão publicada vigente, retomada manual após bloqueio, isolamento de tenant, crédito finito/idempotência e apresentação mobile/teclado.
  - Evidência parcial em `validation.md` (30/11/2026): os resultados focados existentes cobrem compra elegível antes do aceite, bloqueio de upload sem a versão vigente, recusa de versão obsoleta, isolamento de tenant, carteira finita/idempotência, teclado e inspeção sintética em 320/390 px; novo teste de editor comprova retomada apenas após fechar o diálogo e selecionar fotos novamente. A task permanece aberta até os contratos serem reunidos no SHA final de W1 e passarem CI/revisão; os resultados locais não provam comportamento integrado ou operação real.
- [ ] 2.4 Demonstrar CI verde no SHA exato de W1, aplicar a revisão humana exigida e comprovar a recusa de qualquer path que exceda o escopo selecionado.

## 3. Canal protegido do backup global (B1)

- [x] 3.1 Projetar workflow próprio com approval/environment, allowlist exata, fingerprint e bundles imutáveis vinculados a SHA/run; não reutilizar o bridge de inventário como deploy.
  - Evidência: `design.md` define dispatch somente em `main`, validação fail-closed de SHA/CI/paths/blobs, targets e imagens por digest, consumo separado do fingerprint somente-leitura, ambiente `global-backup-release` com revisão obrigatória do proprietário, migrations em ordem e health-check com destino/scheduler inativos. O bridge continua separado e sem deploy. Nenhum workflow, configuração GitHub, migration ou servidor foi alterado. OpenSpec estrito e `git diff --check` passaram após o registro.
- [ ] 3.2 Fixar o bundle de `api`, `web`, `worker` e target `backup-worker` no mesmo SHA; validar builds/smokes offline nas arquiteturas declaradas e ausência de ferramentas especializadas na imagem `api-runtime`.
  - Evidência estática parcial em `validation.md` (29/11/2026, revalidada em 30/11/2026): o Compose aponta `worker` ao target `backup-worker`; o Dockerfile instala ferramentas especializadas nesse target, define `migrate` para o workflow B1 e mantém `api-runtime` separado. O target de runtime `api` é `api-runtime`; o build requer rede e não há workflow/manifesto integrado que fixe IDs das imagens e digest do artifact ao mesmo SHA/run. Não houve build nem smoke de imagem, portanto a task permanece aberta.
- [x] 3.3 Em PostgreSQL descartável, validar a cadeia 0126 → 0127 → 0128 → 0129, ownership, constraints, registros e a recusa de downgrade quando houver dados de operação, retenção ou auditoria.
  - Evidência: a execução PostgreSQL 17.11 de 29/11 validou 0127/0128/0129 (3 passed, 19 deselected); após o lock NOWAIT ser acrescentado a 0127, em 30/11 passaram novamente o teste sequencial de preservação/downgrade vazio e a regressão concorrente (2 passed, 21 deselected). A transação escritora manteve um recibo sintético sem commit enquanto um subprocesso Alembic tentava o downgrade; PostgreSQL retornou conflito NOWAIT na tabela antes do DDL, e após commit do escritor a linha e a revisão 0127 permaneceram. Ruff passou. O servidor temporário usou PostgreSQL 17.11 em rede/container próprios, loopback e tmpfs; container/rede foram removidos pelos IDs verificados e a ausência dos recursos e da porta 15470 foi confirmada. Ver `validation.md` para os hashes e limites; nenhuma migration ou dado operacional foi tocado.
- [ ] 3.3a Implementar o workflow protegido B1 descrito em `design.md`, antes de validar seus limites de falha na task 3.4.
  - Critérios verificáveis: workflow acionado somente por `workflow_dispatch` em `main`; validação fail-closed de SHA completo/reachability, igualdade com o SHA do run, CI verde no mesmo SHA, allowlist exata de paths/blobs e fingerprint do inventário vinculado ao candidato; job de mutação associado ao environment `global-backup-release` com aprovação obrigatória do proprietário; bundle imutável por digest para `migrate`, `api`, `web` e `backup-worker`; preflight da revisão inicial exata, sequência explícita 0127 → 0128 → 0129 e confirmação da revisão final; qualquer divergência/falha interrompe etapas seguintes, conserva schema/dados expandidos e não executa downgrade nem restaura o banco ativo; publicação mantém destino e scheduler inativos. Incluir testes sintéticos de recusa para SHA/CI/path/blob/fingerprint ausente ou divergente e para os resultados de migration/bundle/health que o workflow consiga validar localmente. Testes estáticos verificam o vínculo ao environment; aprovação efetiva/configuração de revisores no GitHub permanece gate externo e não pode ser simulada como concedida.
- [ ] 3.4 Validar falhas em cada fronteira: schema inicial/final divergente, migration interrompida, bundle incompatível, serviço não saudável e aprovação/fingerprint ausente; preservar schema expandido e impedir rollback automático destrutivo.
- [ ] 3.5 Consumir a evidência revisada da task 1.4 local de `add-open-source-global-postgresql-backup`, sem duplicar sua implementação; confirmar snapshot validado mais recente, sem fallback, limpeza imediata de recursos/recibos temporários e somente registro operacional mínimo sanitizado.
- [ ] 3.6 Executar OpenSpec estrito, testes dirigidos, Ruff aplicável, revisão de diff/path/secrets e CI completa do SHA final antes de propor qualquer gate operacional.

## 4. Dependências e gates operacionais

- [ ] 4.1 Demonstrar tasks 4.3/4.4/4.5 de `add-open-source-global-postgresql-backup` pelos canais protegidos e aprovações próprias; restore local sintético não substitui inventário, ensaio ou backup recuperável operacional.
- [ ] 4.2 Antes de qualquer migration/deploy/ativação, apresentar inventário, estado anterior, plano de impacto e recuperação; obter autorização explícita do proprietário para o escopo e o SHA exatos.
- [ ] 4.3 Tratar conversão da carteira real do proprietário como operação separada após backup/restore recuperáveis, preflight de identidade/ledger/quiescência e autorização; não criar saldo inicial, debitar histórico ou reescrever ledger automaticamente.
- [ ] 4.4 Manter scheduler/destino de backup desativados até destino, custódia, capacidade, recuperação e gates operacionais aprovados; registrar estados `unknown`/incertos sem promover sucesso.

## 5. Reconciliação local B1 após integração da #443

- [x] 5.1 Reaproveitar os drafts preservados em worktree nova cf8f9d88, fixar base/allowlist do candidato e registrar proveniência sem alterar a base antiga.
- [x] 5.2 Atualizar o gate aditivo e target migrate para a cadeia até 0132, sem alegar prova de quiescência operacional.
- [x] 5.3 Vincular builds aos contextos corretos, labels de revisão/target e plataforma; validar falhas com fixtures sintéticas e manter o workflow restrito à preparação/revisão de bundle.
- [x] 5.4 Revisar diff, OpenSpec e testes afetados; registrar gates externos e dependências do executor antes de publicar candidato.

## 6. Entrada do executor B1

- [x] 6.1 Verificar identidades das quatro imagens importadas contra recibo de bundle íntegro, plataforma/revision/target, reutilizando a validação existente e sem mutar Docker.
- [x] 6.2 Provar recusa de imagem ausente, extra, duplicada ou divergente e de recibo incompleto antes de qualquer adapter mutável.
- [x] 6.3 Validar diff/OpenSpec/lint e revisão do recorte; registrar que nenhum transporte/aplicação no host foi implementado por esse gate.
- [ ] 6.4 Concluir adapter mutável somente com inventário revisado de escritores/modelos efetivos, drenagem/quiescência, backup recuperável e plano de recuperação compatível; sem isso, não usar o bridge API/web como executor B1 nem invocar Compose genérico. Gate pendente e registrado em design.md.

## 7. Modelos efetivos e drenagem B1

- [x] 7.1 Reutilizar a prova semântica por entrada B1 com identidade de container/image/project exatas, preservando guardas e comandos mutáveis API/web.
- [x] 7.2 Coletar digests/categorias dos modelos declarados no host por leitura, sem imprimir Env ou corrigir divergências automaticamente.
- [x] 7.3 Implementar e validar saída graciosa do preview-adjustment-worker após o ciclo atual por SIGTERM/SIGINT, sem iniciar ciclo seguinte nem mudar fila/retries.
- [x] 7.4 Revisar evidências, classificar divergências e registrar limites para o executor: imagem publicada, quiescência real, compatibilidade e autorização operacional continuam separados.

Evidência7.2: API e worker geral comprovados; quatro consumidores recusados por semantic_mismatch_environment. Coleta concluída não significa que todos os modelos foram aprovados. Bloqueio e resultados em writer-runtime-inventory-20261201.md; não fechar6.4/3.3a.

## 8. Diagnóstico complementar dos modelos — somente leitura

- [x] 8.1 Delimitar as diferenças de environment dos quatro consumidores por chave/categoria, sem emitir valores/segredos ou normalizar divergências como aprovação. Evidência: writer-model-reconciliation-20261201.md, chaves TOTP/APP_VERSION sem valores.
- [x] 8.2 Conferir a origem e a forma de resolução dos modelos declarados, preservando runtime, arquivos privados, filas e serviços de terceiros. Evidência: quatro fontes protegidas exatas, validador existente e fingerprints estáveis; diferenças adicionais de labels/cgroup/hostname ainda impedem aprovação.
- [x] 8.3 Registrar a evidência sanitizada, a continuidade dos hotfixes integrados e os bloqueios/decisões necessários para 6.4; não habilitar mutação nem tratar diagnóstico como prova de quiescência. Evidência: writer-model-reconciliation-20261201.md e release-reconciliation-queue.md; 6.4 continua aberta.

## 9. Preparação local da adoção dos modelos B1

- [x] 9.1 Definir contrato do preparador puro, pins de identidade/configuração, saída sanitizada e separação da futura adoção operacional. Contrato em design/delta spec validado com OpenSpec strict antes do código.
- [x] 9.2 Reaproveitar a tradução semântica existente com entrada própria B1, preservando TOTP, versão, labels, hostname, cgroup e políticas sem ampliar as guardas públicas API/web. Evidência inicial: suite dirigida com 89 aprovações, incluindo guardas antigas; conclusão da revisão em 9.3.
- [x] 9.3 Validar preservação e recusas com fixtures sintéticas, revisar diff/segredos/pins/OpenSpec e registrar limites; manter 6.4 e instalação/resolução no host pendentes. Evidência: model-adoption-local-validation.md, 187 testes/191 subtestes e 21 testes de política locais; CI run 46739331845 aprovado no SHA d81d303e735ca3a4280b31dd8192daa77a0862fe, PR #470 pronta para revisão. Registro pós-CI preservado localmente sem alterar o HEAD validado.

## 10. Validação local da resolução Compose B1

- [x] 10.1 Especificar vínculo entre proposta preparada, resolução independente e runtime revalidado, sem aprovação/instalação implícita. Contrato em design/spec validado antes do código.
- [x] 10.2 Implementar conferência da saída resolvida e preservar literais privados contra interpolação, com fronteira de resolução explícita e erros sanitizados. Módulo com 49 testes aprovados, incluindo seis roundtrips Compose reais e recusas de drift/perda de configuração.
- [x] 10.3 Testar roundtrip com Compose real e fixtures sintéticas, negativas de drift/perda/escopo/imagem, revisar segredos/OpenSpec e registrar evidência; execução operacional permanece separada. Evidência: compose-model-validation.md; 207 testes/191 subtestes e 21 testes de política locais; CI run 46750355208 aprovado no SHA a2f8a8db981557d305c8626e1c3d4c356fc8a979. PR #471 pronta para revisão; merge e aplicação no servidor não autorizados nesta etapa.

## 11. Prova somente leitura dos modelos B1 no host

- [x] 11.1 Revalidar host/identidades/imagens/saúde dos quatro consumers e vincular a fonte da prova ao SHA main aprovado, mantendo snapshots privados no host. Evidência: host-model-proof-20261201.md; primeira prova com blobs e7ff07f3, repetição com candidata explicitamente identificada após limitação MemorySwap reproduzida.
- [x] 11.2 Preparar/resolver/conferir propostas dos quatro consumers somente em memória com Compose config, sem instalação/mutação e com revalidação do runtime após resolução. Evidência: host-model-proof-20261201.md; quatro propostas verified/review_required/not_performed, runtime estável.
  - Primeira prova com main e7ff07f3 recusou MemorySwap; implementar/testar representação exata memswap_limit e repetir a prova sem alterações no host, distinguindo código local da main aprovada.
- [x] 11.3 Registrar somente resultados sanitizados, fingerprints e limites; manter bloqueios/instalação/drenagem de 6.4 separados e revisar OpenSpec/segredos. Evidência: host-model-proof-20261201.md; CI run 46759750144 aprovado no SHA 5ffc8ea3fa345d22eaa6578dadad1333fbb24105. PR #472 pronta para revisão; sem instalação de modelos ou autorização de merge/deploy nesta etapa.

## 13. Instalador privado dos modelos B1

- [x] 13.1 Implementar instalação imutável dos quatro modelos com reutilização dos validadores, binding/lock/revalidação, staging privado e publicação sem sobrescrita; sem operação remota.
- [x] 13.2 Validar preservação, permissões POSIX, recusas de links/drift/destino existente e saída sanitizada com fixtures; revisar diff e OpenSpec, CI do SHA final antes de integração.
- [x] 13.3 Somente após revisão operacional, provisionar raiz e instalar modelos no host por canal protegido; confirmar recibo e runtime intacto. Esta task não é autorizada pelo aceite local/CI.
- [x] 13.4 Corrigir raiz fixa para /var/lib/markina-gallery/b1-writer-models, validar contrato e CI antes de13.3; preservar deploy-state e suas permissões. Alteração e instalação restrita após gates autorizadas em02/12/2026.

## 14. Coordenador local de parada sem força

- [x] 14.1 Implementar coordenador dos seis writers com pré-validação de modelo/handler, SIGTERM API antes dos consumidores, deadlines sem kill, saída normal e ausência de outras sessões; recibos sanitizados em falha parcial, sem operações remotas.
- [x] 14.2 Validar ordem, drift, falta de handler, timeout, falha de sinal, OOM/exit e sessões remanescentes com fixtures; registrar evidência e CI final.
- [ ] 14.3 Preparar transição compatível do ajuste legado, manutenção e adapter de observação/sessões protegido. Operação de parada/migration/publicação requer inventário e autorização próprios.

## 15. Transição inicial do ajuste legado

- [x] 15.1 Implementar fluxo local separado, reaproveitando pré-condição de ociosidade e exigindo imagem legada exata, rechecagem, um único SIGINT e exit130, sem força/restart/migration.
- [x] 15.2 Validar fila ativa, transações, drift, timeout, reaparecimento de trabalho, retorno inesperado e erros sanitizados; CI final e revisão antes da integração.
- [ ] 15.3 Completar manutenção e adapters de observação/sessões vinculados ao host, apresentar janela e impacto antes de operar. Nenhuma execução remota autorizada por esse contrato local.

## 16. Observação real e candidata privada de manutenção

- [x] 16.1 Implementar adapter Docker/SQL somente leitura e identidade/lifecycle/handlers vinculados a plano aprovado, sem sinal ou operação remota.
- [x] 16.2 Preparar candidata de manutenção preservando hashes/configuração comprovados e binds somente leitura; sem aplicar/recarregar proxy.
- [x] 16.3 Validar contratos de contagens, identidades, drift, erros sanitizados e configuração Nginx com fixtures; integrar CI e registrar limites. Evidência: PR481/head3f1b16c4, CI46974780065 completed/success; merge7764f0d9. Sem operação de manutenção no servidor.
- [ ] 16.4 Conectar manutenção ativa/reversão e observação ao executor operacional após plano de impacto/aprovação próprios; não considerar biblioteca isolada executor6.4 concluído.

## 17. Modelo privado da manutenção Nginx — preparação local

- [x] 17.1 Preparar par original/candidato em memória com modelos resolvidos e runtime comprovados, alterando somente a origem do bind nginx.conf; preservar originais e guardas API/web. Evidência:19cenários próprios e resolução Compose real em memória no host, com provenance autenticada e todos os bindings de containers inalterados; ver maintenance-window-plan.md/validation.md.
- [x] 17.2 Validar preservação/recusas e integração CI proporcionalmente ao recorte; registrar plano de aplicação/reversão e limites operacionais. Evidência: PR482/head72a70881 CI verde, merge56d5f13d; modelo privado resolvido sem operação remota.
- [ ] 17.3 Aplicar/reverter somente após inventário atualizado, CI/SHA exatos, instalação privada e aprovação operacional próprios; a preparação não autoriza recriação do Nginx.

## 18. Ligação local da sequência inicial com o ajuste legado

- [x] 18.1 Reutilizar drenagem normal para os cinco produtores compatíveis e ligar à transição legada, exigindo manutenção, modelos completos e sessões finais zero; preservar contrato normal dos seis writers. Evidência:17cenários novos/71aprovações com os coordenadores existentes, sem sinal real; CI final pendente em18.2.
- [x] 18.2 Validar sequência, bloqueios e recibos sanitizados com os coordenadores existentes; integrar CI e registrar limites sem sinais reais. Evidência: PR483/heade6014475 CI verde, mergeaf15d1ec; CI push/main46990829958 completed/success.

## 19. Executor local da manutenção reversível

- [x] 19.1 Implementar instalação privada imutável e journal B1 vinculados a SHA/fingerprint/modelos/bytes, com lock comum real e sem alterar provenance/bridge. Evidência: testes POSIX em root Linux conferiram publicação sem sobrescrita,0600/0700, links/hashes/lock ocupado ou substituído e erros sanitizados.
- [x] 19.2 Implementar aplicação/reversão restrita ao Nginx comprovado, parada graciosa sem força, recriação exclusiva e verificação de configuração/HTTP/peers; persistir tentativas antes de comandos e recusar repetição incerta. Evidência: roundtrip por fronteiras Docker/HTTP sintéticas e teste de sintaxe Docker real isolado,45aprovações no recorte. CI final permanece19.3; operação remota não executada.
- [x] 19.3 Validar fronteiras e roundtrip em ambiente sintético isolado, revisar diff/segredos/OpenSpec e CI; manter instalação/operação no servidor sujeitas a autorização própria. Evidência: CI47001504386/head1deabf68 completo/success e merge486da8381e2, sem operação remota. Extensões locais da task22 ainda exigem CI própria.

## 20. Adapter de drenagem do host

- [x] 20.1 Ligar observador/modelos instalados e manutenção autenticada aos coordenadores existentes, mantendo lock comum e journal separado de sinais antes de cada envio. Evidência:8cenários integrados próprios e rodada121passed com os componentes existentes antes de duas regressões finais; nenhuma chamada mutável no host.
- [x] 20.2 Validar conexão e recusas com fixtures integradas e CI; preservar gates de migration/publicação e aprovação operacional. Evidência: conteúdo485 incorporado integralmente na486/head1deabf68, CI47001504386success, ancestralidade54eb3477→mainda8381e2 comprovada. Reforço local de fingerprint na task22 ainda exige CI própria.

## 21. Modelos candidatos dos serviços da publicação B1

- [x] 21.1 Reutilizar tradução/prova/replacement existentes para preparar modelos privados de API/web/worker/ajuste, vinculados às quatro imagens do bundle, sem aplicar serviços ou alterar consumidores faciais/DB. Evidência:9cenários próprios/25aprovações com a prova de runtime existente, nenhum I/O; resolução/compatibilidade permanecem pendentes no resultado.
- [x] 21.2 Validar pins, defaults herdados, preservação de configuração e recusas; reconciliar paths e CI antes do executor de publicação. Evidência:13contratos locais de modelos e CI47013933473 completo/success no heada809f1ca da487, integrada em b9599baa804fd9b2f64e01907062cac3ac4f9425. Extensões do loader22.5 ainda locais, sem operação remota.

## 22. Execução coordenada da publicação inicial B1

- [x] 22.6 Preservar ausência de LANG nos dois workers diante do novo default da imagem, por unset explícito Compose/Engine; validar sem ampliar a aceitação de defaults ou o canal API/web, revalidar modelos reais somente leitura e integrar por CI. Evidência:85testes/56subtestes locais, regressão adicional do pin, CI47104576547 SUCCESS/headf9c0539b; PR491 integrada em98319d94. Sem operação remota.

- [x] 22.1 Preparar programa privado e imutável de publicação vinculado a bundle/modelos/manutenção/drenagem/compatibilidade, preservando containers e modelos anteriores para recuperação. Evidência local:6casos do programa/staging, root0700/0600/NOREPLACE e revalidação de sources/imagens; programa permanece review_required e hashes de evidência ainda precisam autenticação pelo caller. Execução22.2–22.4 e CI22.5 pendentes.
- [x] 22.2 Ligar programa ao lock/journal, backup recuperável e cadeia migrate existente; recusar retorno incerto sem downgrade/restore/retry automático. Evidência local:13contratos POSIX de programa/dados, incluindo autenticação de evidências, ordem backup→migration e preservação em falha. Fronteiras Docker/externas sintéticas; não equivale a operação remota.
- [x] 22.3 Publicar somente API/web/worker/ajuste pelos IDs verificados e retomar faciais comprovadamente compatíveis, conferindo saúde/versão/flags inativas e preservando demais recursos. Evidência local: fluxo integrado e recusas de saída anormal/novo serviço/peer extra; originais retidos e faciais com mesmos IDs/imagens. CI e caller em22.5; nenhuma publicação real.
- [x] 22.4 Reabrir tráfego somente com inventário final reconciliado ao programa aprovado, sem reutilizar a exceção de peers da drenagem nem alterar manifests históricos. Evidência local: roundtrip real de lock/arquivos com Docker/HTTP sintéticos, reverse comum continua recusando peers alterados e reabertura dedicada recusa duplicata não registrada;18contratos aprovados no conjunto programa/publicação.
- [x] 22.5 Validar fluxo/falhas com fronteiras sintéticas e gates existentes, revisar paths/segredos/OpenSpec e CI; preparar caller protegido antes de qualquer janela operacional. Evidência: conjunto489+490 validado no CI47027852987/head273bbaf3,14checks aplicáveis SUCCESS, merge3e42ae58f09e19d7af65084587120e1d94c6ff05. Caller/workflows preparados; isso não fecha os gates operacionais1.3/3.5/4.x/6.4/16.4/17.3 nem declara execução real da compatibilidade/publicação.
  - Continuação isolada em codex/b1-protected-publication-channel-20261203, baseada no head487a809f1ca ainda emCI: staging agora conserva o contexto de drenagem pelo mesmo fingerprint, e loader privado reconstitui objetos a partir de SHA/digests e bundle real em cache fixo.7contratos próprios aprovados. Integração do transporte/workflow/autenticação e provisão real permanecem abertas; esse loader não constitui autorização operacional.
  - Continuação pós488 na branch codex/b1-protected-publication-caller-20261203: transporte stdin privado, imports pinados, autenticação remota e workflow próprio implementados localmente.20contratos aprovados; revisão/CI ainda pendentes. Não fechar22.5: cache/manutenção/programa/evidências não foram provisionados e falta execução dedicada de compatibilidade dos faciais com0133. O novo caller recusa esse gate ausente; não usa CI genérica como substituto.
  - Preparação independente da prova de compatibilidade em codex/b1-facial-schema-compatibility-20261203: controlador e workflow próprios usam PostgreSQL temporário networknone e probes explícitos nas três imagens antigas, sem entrypoint de worker/Redis/fotos/DSN ativo. Contratos locais e fixture real em validação; execução no host e publicação continuam sem autorização por esse código.

## 23. Reconciliação do transporte restrito e versões da preparação

- [x] 23.1 Delimitar falha47120087838: cinco configurações SSH ausentes em global-backup-release e disponíveis apenas em production; falha antes do SSH, diretório/probes inexistentes, preparação98319d94 preservada. Conferir política production com mesmo reviewer132176760 e canal de comandos restritos existente.
- [x] 23.2 Usar environment production para operações no host, mantendo revisão do bundle em global-backup-release e aprovação real por reviewer/CI/SHA; transportar somente JSON pelo stdin e opcode B1 fechado no wrapper, com launcher/caller pinados, sem aceitar shell enviado pelo cliente ou criar/copiar credenciais. Implementação local validada nos107contratos Linux e regressões reais do wrapper; não instalada no host.
- [x] 23.3 Versionar diretórios de novos planos por SHA além do hash da candidata, com modelos apontando à sua própria versão; preservar leitura dos planos legados e não sobrescrever preparação98319d94 para uma nova unidade. Contratos de isolamento/legacy/mismatch aprovados; preparação remota98319d94 preservada.
- [x] 23.4 Validar contratos afetados e integração/CI. Antes de operar, apresentar plano próprio para instalar somente a extensão B1 no wrapper restrito e preparar nova unidade aprovada; não instalar wrapper, alterar segredos ou repetir ensaio automaticamente com a execução falha. Evidência: PR492/CI47125060039 e main376420b1/CI47131580554 success; pacote47137305846 validado, candidata38ffefce e plano operacional preparados. Autorização/instalação remotas e compatibilidade real continuam pendentes nos gates operacionais.

## 24. Recibo obrigatório e chamada explícita

- [x] 24.1 Delimitar verde sem execução47156451714: sem recibo/diretório de prova; journalSSH confirmou chave CI sem forcedcommand. Comando antigo era somente atribuição shell. Probe de JSON inválido na chamada explícita alcançou caller protegido e recusou antes de operar.
- [x] 24.2 Executar wrapper explicitamente no workflow e exigir recibo único com SHA/run/attempt/schema/cleanup/provas correspondentes; publicação exige phase/sha/fingerprint. Validar recibo vazio/adulterado e manter pins existentes do wrapper/caller.
- [x] 24.3 Integrar por CI e preparar unidade revisada sem repetir restore ou alterar wrapper/chaves; não contar run47156451714 como compatibilidade validada nem rerun attempt2. Evidência: PR493/main1cf2dddd, CI47165400642 e bundle47169903845 success; preparação privada concluída com todos os bindings preservados. Ensaio real47174049602 despachado, ainda sem prova de compatibilidade.

## 25. Peers históricos preservados — proposta aguardando revisão

- [x] 25.1 Aprovar contrato estrito para distinguir IDs operacionais dos peers históricos parados individualmente inventariados, sem exclusão, início ou alteração dos históricos e sem aceitar duplicatas desconhecidas/ativas. Autorização expressa do proprietário recebida03/12/2026; contrato adicional documentado antes do código.
- [x] 25.2 Após aprovação, vincular snapshots exatos desses peers ao fingerprint privado da drenagem/loader e conferir identidade/configuração/estado parado em toda observação; preservar recusa padrão quando não há inventário explícito. Validar histórico legítimo preservado e recusa de histórico retomado/alterado/desconhecido/duplicata ativa. Evidência:87contratos Linux aprovados; reconhecimento somente leitura no host passou com38históricos, sete roles operacionais e seis modelos, sem escrita/sinais. CI ainda pendente25.3.
- [x] 25.3 Integrar somente correção por CI, preparar programa privado concreto do SHA aprovado e apresentar janela de publicação para autorização própria. Reutilizar provas cujas premissas/blobs não mudaram; não reetiquetar bundle nem alterar a proveniência do ensaio1cf2dddd. Evidência:PR494/main09ab49ed/CI47182804784/bundle47193817726 verdes; compatibilidade47201233387 comprovada; programa a1da8173 preparado e relido com38históricos/zero tentativas. Janela concreta apresentada, publicação operacional ainda aguarda autorização própria.

## 26. Leitura de configuração protegida pelo probe de sintaxe

- [x] 26.1 Reproduzir e corrigir somente a leitura DAC do probe isolado, mantendo arquivos0600/UIDs/binds do servidor e rootfsRO/networknone. Falha47204503196 ocorreu antes de manutenção/migration, journalsyntax_start_attempted e probe5af6b5e exited1; nove bindings ativos iguais. Não repetir programa recusado.
- [x] 26.2 Validar recusa anterior e leitura corrigida com arquivo sintético0600/uid1001, regressões do executor, lint/OpenSpec/CI; preparar plano de nova unidade somente após integração, preservando journals/recursos da falha. Evidência:56contratos e reprodução real, CI495/mainba7e11f9 verde, bundle47215929533 e prova47217963908 aprovados, programa cd09e981 preparado/relido sem tentativas. Publicação ainda aguarda autorização própria.

## 27. Comparação semântica de MaskedPaths sem perda de proteção

- [x] 27.1 Reproduzir diferença somente de ordem e normalizar exclusivamente MaskedPaths na projeção Nginx B1, preservando comparação dos demais campos, hashes brutos de peers e plano/fingerprint privado; recusar valores inválidos/duplicados e alterações do conjunto pela prova semântica existente.
- [x] 27.2 Validar permutação e recusas em testes do executor/programa/loader, lint/OpenSpec/CI; reconciliar inventário/proveniência do Nginx recuperado antes de qualquer novo plano/janela. Nenhum deploy autorizado por esta correção. Evidência:61testes/Ruff/OpenSpec, CI496/mainfd6bd84c verdes, proveniência/inventário do Nginx recuperado conferidos; bundle47231274034/prova47232703667 aprovados, programa f04d2767 relido e _verify/HTTP reais readonly passaram. Janela operacional pendente.

## 28. Diagnóstico somente leitura da autenticação do workflow

- [x] 28.1 Delimitar recusa47233863680 antes de operações: journals prepared/zero tentativas, nove bindings preservados, loader/_verify/HTTP passam. Validar CI/main, identidades e revisões/bundle/provas em leitura, sem fabricar estado _validated nem reexecutar programa.
- [x] 28.2 Executar diagnóstico de GitHubAPI com token efêmero do próprio Actions em branch isolada, apenas GET e logs de gate/tipo/status sanitizados, sem environment/SSH/secrets de produção/comandos de deploy. Não modificar política de revisão. Resultado deve diferenciar falha de permissão/metadados de hipótese transitória; não declarar causa sem evidência.
- [x] 28.3 Corrigir somente a repetição indevida de `nginx -t` durante drenagem e validar gates afetados com observabilidade sanitizada. PR #498, run CI 47286666940 no SHA 3c283b5b08f7b2752f3a9927513d54690a5b3df4 passou; o teste POSIX do executor B1 e `homolog-inventory-policy` passaram. Nenhum deploy foi iniciado pelo evento pull_request. Preservados os limites sem retry/rollback/restore cego.

## 29. Pré-validação protegida e diagnóstico sanitizado

- [x] 29.1 Acrescentar modo preflight_only explícito/default verdadeiro no workflow de publicação, selecionado e autenticado pelo caller e recibo próprios; validar as mesmas evidências/estado/modelos/saúde antes de qualquer execução, sem criar/parar/remover containers, alterar arquivos de estado ou migrar. Aprovação de preflight não pode autorizar execução mutável.
- [x] 29.2 Compartilhar os checks de dados entre preflight e execução para evitar divergência; exigir pré-validação também antes de publicação mutável e registrar somente códigos/tipos/frames internos sanitizados em falha, nunca mensagens/locals/token/headers.
- [ ] 29.3 Validar permissão restrita, ausência de efeitos e recibos cruzados recusados, integrar CI, atualizar somente pin B1 do caller preservando os outros canais do wrapper e preparar unidade conforme SHA final. Executar primeiro preflight real com revisão autenticada; publicar somente com esse caminho comprovado e dentro da autorização vigente.

## 30. Continuidade após a expansão concluída no run 47308398162

- [ ] 30.1 Implementar e validar a prova anterior vinculada ao run, revisão, journals, mesmo banco, custódia, backup, schema e ausência de alteração de serviços. Recusar prova ausente, divergente ou com publicação iniciada.
- [ ] 30.2 Ligar a prova a um programa novo, incluindo preparação, preflight e publicação sem fase de dados, com rechecagem do schema e das sessões após drenagem. Validar o caminho normal e o de continuidade com fixtures isoladas.
- [ ] 30.3 Validar o SHA final no CI, preparar bundle e inventário protegidos e executar o preflight somente leitura do novo programa. Concluir a publicação e verificar o recibo e a saúde no host sob as aprovações da janela.

## 31. Correção da observação na janela B1 recuperada

- [x] 31.1 Tratar a saída zero concorrente com o probe somente para writer com SIGTERM registrado, preservar recusas e ampliar o diagnóstico sanitizado. Validar o caso reproduzível e os controles negativos.
- [x] 31.2 Permitir novo ID do Nginx restaurado apenas com equivalência dos modelos originais protegidos. Validar a recriação verdadeira e a recusa em caso de drift.
- [ ] 31.3 Integrar com CI verde, revalidar inventário no SHA final e repetir primeiro o preflight protegido antes de uma nova janela.


## 32. Inspeção real do unset LANG

- [x] 32.1 Reproduzir marcador bare LANG na inspeção e corrigir somente normalização B1, preservando recusas e bindings.
- [ ] 32.2 Validar regressões focadas e Engine Linux; reconciliar inventário dos candidatos preservados após recuperação parcial antes de novo programa.
- [ ] 32.3 Integrar correção por CI e preparar próxima janela somente com prova atualizada.

## 33. Compatibilidade FastAPI/OpenTelemetry
- [x] 33.1 Reproduzir FastAPI0.165.1/API1.46.0 falhando por get_logger e comprovar HTTP200 com API1.44.0.
- [x] 33.2 Fixar combinação e validar HTTP por socket local, pip check e gates aplicáveis antes do push.
- [ ] 33.3 Integrar por CI e revalidar imagem candidata antes da próxima publicação.

## 34. Proveniência histórica e pins HTTP
- [x] 34.1 Reproduzir recusa do blob requirements e reconhecer somente delta HTTP aprovado na continuidade expandida, mantendo caminho inicial estrito.
- [ ] 34.2 Validar recusas para dependências/ferramentas alteradas, revisão e CI; preparar novo pacote sem repetir programa recusado.

- [x] 34.3 Validar na entrada protegida a ordem expansão antes de restore, mantendo a rejeição sem efeitos e o caminho inicial estrito.
