# Tasks

## 1. Reuso e escopo

- [x] 1.1 Mapear funções comuns de identidade, bundle, locking, Compose e journal e implementar o adaptador pós-B1 sem copiar a engine; verificar com caracterização que B1 continua recusando 0134 e o canal comum continua recusando schema incompatível. Documentar funções extraídas e consumidores afetados.
- [x] 1.2 Implementar programa/recibo de preparação com identidade própria, vínculo ao SHA/run/attempt/digests e invariantes do estado B1 publicado; testar adulteração de campos, fonte encerrada inválida e ausência de efeitos de publicação.

## 2. Migration e recuperação

- [x] 2.1 Implementar entrada protegida exclusivamente 0133 → 0134 com revisão/parent/hash verificados antes de acesso mutável; testar recusa de head/branch/arquivo divergentes, origem 0126, origem 0134 sem recibo próprio e retomada válida sem upgrade repetido.
- [ ] 2.2 Integrar pause, backup compatível, preservação de originais e fronteiras do journal; testar falha/timeout antes da migration, interrupção após 0134, falha de serviço e recuperação aditiva sem downgrade nem restauração do banco ativo.
- [ ] 2.3 Provar em PostgreSQL/containers sintéticos exclusivos a compatibilidade dos escritores e imagens retidas com 0134, preservação de paletas e dados existentes, recusas e cleanup; reutilizar a prova local 08b5f9c301b542c28eea603876dc311f somente onde os inputs permanecerem válidos.

## 3. Workflow e pré-condições

- [x] 3.1 Implementar workflow manual dedicado separando preparação, inventário read-only e release, com gate de main revisada/CI do SHA exato, artefatos por digest e fingerprint explícito; testar que PR/push/preflight não iniciam release e que fingerprint ausente/divergente bloqueia antes de mutação.
- [x] 3.2 Preparar suporte/allowlist de host estritamente necessário e seu plano de instalação, sem executá-lo; verificar parser de comandos/argumentos, minimização de segredos e recusa de operação fora de escopo. Documentar autorização operacional separada para qualquer provisionamento.
- [x] 3.3 Validar modelo sintético de nove serviços com troca limitada aos quatro serviços de aplicação; provar que volumes, mídia, ledger, flags/configuração e recursos de terceiros são preservados, e que escritor incompatível impede avanço.

## 4. Revisão integrada

- [ ] 4.1 Revisar diff e consumidores por duplicação, código morto e regressões na área alterada; executar testes focados, lint, checks de workflow, OpenSpec e CI do SHA combinado. Registrar evidências reutilizadas, limites e revisão humana; não marcar por CI de um SHA anterior.
- [x] 4.2 Concluir os esclarecimentos e ajustes solicitados da UI com conferência visual autorizada, inclusive Monitor e Aparência, preservando gates técnicos e distinção de fixtures; registrar aceite explícito e testes afetados no SHA final.

## 5. Operação autorizada

- [ ] 5.1 Após revisão/CI e antes de mutação, coletar inventário protegido atualizado e apresentar SHA/imagens, schema, serviços, capacidade, portas/domínio, backup, impacto e rollback para autorização operacional explícita; verificar fingerprint e registrar GO/NO-GO sanitizado.
- [ ] 5.2 Somente com autorização específica, instalar suporte aprovado se necessário e executar o release delimitado; verificar migration 0134, saúde dos nove serviços, HTTP local/HTTPS, telas autenticadas, dados/configurações preservados e recibo próprio, ou registrar falha/recuperação sem alegar sucesso.

## Workflow follow-up

- Conversão e abertura histórica da carteira, task 3.7c, recuperação fria real e ativação automática do backup conservam changes/gates próprios. Não executar como consequência implícita deste release.
- Sincronizar spec principal e arquivar somente após revisão humana e evidências operacionais exigidas.


## Evidência e pendências da candidata local

Os seis itens técnicos previamente concluídos correspondem ao código/contratos locais descritos em validation.md e operational-plan.md: **219 testes POSIX e 24 subtests**, **13 contratos de manifesto com Git real**, **35 testes backend**, **110 testes frontend em nove módulos**, build/TypeScript, lint e OpenSpec. O aceite posterior da UI consta em 4.2. Essas evidências não representam execução do canal no servidor.

- **2.2 parcial:** pause/backup/falhas, preservação de evidências e retomada estrita antes da troca estão implementados/testados. Não existe retry/recuperação automática após troca parcial de serviços. O procedimento específico de recuperação requer reconciliação do inventário, compatibilidade real dos binários e autorização antes de GO; preservar originais não basta para marcar rollback concluído.
- **2.3 parcial:** PostgreSQL sintético real e probes com imagem local anterior passaram; o ensaio com as três imagens realmente retidas no servidor depende do bundle/inventário aprovados e do workflow protegido. Prova 08b5f9c301b542c28eea603876dc311f reutilizada somente no escopo de dados/paletas de dois Tenants.
- **4.1 reaberta para a correção do empacotamento:** CI #1692 aprovou fbec2acc com a regressão corrigida (25 testes locais, limite 12 preservado). PR #508 integrada em main d75ae9f0 com árvore idêntica e CI de push #1693 aprovada para o SHA exato. O bundle 47538691725 revelou uma linha de digest duplicada em `review`. A correção exige CI e bundle do SHA que a receber.
- **4.2 concluída:** após a prévia e conferência cliente (47 checks e 168 testes), o proprietário solicitou “Podemos continuar com o deploy” em 05/12. Aceite para avançar com a UI de 9a31ee3d; os ajustes seguintes preservam a interface e seus contratos (CI e otimização de leitura da faceta de legado). Fixtures não provam operação real nem aparelho físico. O GO operacional permanece separado.
- **5.1/5.2 pendentes:** diagnóstico read-only de 05/12 confirma schema 0133, dez componentes saudáveis (incluindo Redis) e HTTP local/público 200. O inventário protegido 47533959432 vale para d75ae9f0. O bundle 47538691725 foi construído e a etapa de revisão falhou. Após a CI da correção, renovar a capacidade para o novo SHA e repetir o bundle em primeira tentativa. Proposta local de wrapper preserva os pins instalados e adiciona apenas o seletor pós-B1. Compatibilidade real, restore 0133, recuperação parcial e autorização operacional continuam pendentes.

Restam cinco tasks nesta change (2.2, 2.3, 4.1, 5.1 e 5.2), agrupadas em três etapas: validar a correção na CI, fechar pacote, provas e inventário, depois publicar e verificar pelo caminho protegido. A change continua ativa, sem sincronização/arquivamento automático.

## 6. Caminho protegido da recuperação após troca parcial

- [x] 6.1 Implementar e testar inventário autenticado de recuperação no schema 0134, com estado incerto recusado e fingerprint determinístico por inventário.
- [x] 6.2 Implementar compensação e reabertura com journal próprio, lock e autorização exata. Provar preservação de originais, candidatos, schema e peers.
- [ ] 6.3 Integrar workflow protegido de inventário e aplicação. Exercitar a recuperação e as recusas em CI, e revalidar as evidências vinculadas ao novo SHA antes de fechar 2.2 e pedir GO.
