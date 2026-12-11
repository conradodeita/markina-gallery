# Tasks

## 1. Contrato e compatibilidade local

- [x] 1.1 Após revisão humana desta proposta, fixar no contrato operacional o produto integrado, a cadeia 0135 → 0136, hash da migration e limites de escopo. Testar rejeição de conteúdo/revisão/SHA divergentes e registrar os valores na documentação.
- [x] 1.2 Ensaiar expansão em PostgreSQL sintético com código antigo/novo e consumidores ativos, incluindo uma busca durável admitida antes do DDL. Verificar defaults, preservação de dados/filas, conclusão/retomada pelo mesmo consumidor e inicialização no schema expandido; documentar quais fontes representam os runtimes e o que ainda depende de inventário remoto.
- [x] 1.3 Ensaiar contenção real no tenant, fixar limites curtos de lock/statement e verificar timeout, rollback integral, ausência de cancelamento de sessões concorrentes e ausência de retries persistentes. Registrar tempos/limites e evidência reproduzível.

## 2. Artefatos e inventário protegido

- [x] 2.1 Implementar manifesto de artefatos e comparador de fontes/configuração para API/web, preservando módulos faciais, modelos, dependências e correções já publicadas. Testar rejeição de regressão, papel trocado, imagem/hash divergente e artefato parcial; documentar as provas exigidas antes da troca.
- [x] 2.2 Implementar operação somente leitura para inventário minimizado de schema, serviços/imagens, peers, portas/domínio, locks e filas agregadas. Testar fingerprint determinístico para o estado relevante, minimização de dados e recusa de coleta incompleta sem tocar serviços ativos.
- [x] 2.3 Implementar workflow manual com operações e aprovações separadas, CI push do SHA integrado e proteção por fingerprint. Testar ausência de deploy por push, recusa sem autorização/CI/ancestry e reuso seguro do lock/journal; não alterar publicadores históricos.

## 3. Expansão, troca e recuperação

- [x] 3.1 Implementar executor limitado a 0136 com backup consistente verificável pelo mecanismo existente, journal anterior aos efeitos e retomada idempotente. Testar schema inesperado, backup inválido, resposta perdida antes/depois do commit e expansão já concluída, sem downgrade/stamp nem parada de workers.
- [x] 3.2 Implementar preparo/verificação de candidatos e troca somente de API/web com encerramento gracioso, originais retidos e peers intactos. Ensaiar sucesso, timeout sem SIGKILL, falha antes da troca e troca parcial; medir a pausa e comprovar que a busca já admitida conclui e seu resultado pode ser retomado.
- [x] 3.3 Implementar inventário/recuperação próprios por identidade, mantendo 0136 e preferências. Testar retorno compatível, identidade incerta e bloqueio de retorno automático à API antiga quando existir preferência restrita, sem alterar preferência, dados, filas ou workers.

## 4. Revisão e integração do suporte

- [x] 4.1 Revisar diff, consumidores e reuso delimitado; registrar manutenção elegível ou ausência de oportunidade segura. Executar OpenSpec strict, lint e testes operacionais/integração proporcionais, incluindo política de workflow e regressões afetadas. Reutilizar a CI do produto enquanto fontes/deps não mudarem; não declarar prova de produção com ensaios sintéticos.
- [x] 4.2 Criar PR restrito ao suporte operacional após gates pré-push e confirmar CI; integrar somente após autorização humana específica de merge. Registrar SHA/recibo e estado das demais operações sem polling contínuo quando só CI estiver pendente.

## 5. Gates operacionais separados

- [x] 5.1 Após autorização específica do proprietário e do ambiente protegido, obter inventário atual e preparar artefatos remotos aprovados. Conferir compatibilidade dos runtimes efetivos com as provas locais e apresentar imagens, fingerprints, schema, portas/domínio, backup, limites e pausa medida. Divergência exige reconciliação, sem trocar serviços nesta task.
- [ ] 5.2 Somente após aprovação do inventário e plano concretos, executar expansão/troca autorizadas e verificar schema, peers, saúde local/HTTPS e retomada. Registrar journal/recibo, limites e eventual bloqueio de aceite autenticado; não criar buscas biométricas reais como teste nem declarar conclusão sem evidência.

## 6. Reconciliação da falha de preparo

- [x] 6.1 Reproduzir a recusa sem diagnóstico suficiente com fixtures sintéticas; acrescentar fases e diferenças minimizadas ao coletor/revalidador, além de observar as tags exatas de preparo parcial sem mutação ou adoção. Validar que drift real continua recusado, valores privados não são emitidos e erro de coleta não vira inventário aprovado.
- [x] 6.2 Revisar diff restrito ao suporte, executar lint/OpenSpec/testes afetados, enviar correção por PR e verificar CI. Integração requer autorização de merge; inventário/preparo real requer os gates existentes e nunca repetição cega da execução falha.

## 7. Reconciliação das referências de candidatos

- [x] 7.1 Isolar referências de candidatos por produto/SHA de suporte e verificar as duas vagas antes de efeitos de preparo; manter imagens anteriores e recusa na mesma revisão ocupada. Atualizar inventário para observar referências legadas/atuais e testar preservação, ausência de probe/build/tag se houver colisão, validação de entradas e erros de daemon.
- [x] 7.2 Revisar diff e evidências, executar testes/lint/OpenSpec/gates pré-push e enviar PR restrito. Confirmar CI e obter autorização de merge antes de atualizar suporte operacional; novo preparo requer inventário/fingerprint aprovados, sem afrouxar guardas.

## 8. Recusa da publicação e passagem dos candidatos

- [x] 8.1 Reproduzir em fixtures sintéticas de inventário a recusa após backup por perda dos IDs dos candidatos parados; encaminhar os IDs verificados durante a expansão e revalidar os candidatos antes da exclusão. Verificar sucesso da sequência e recusa de candidato alterado/extra e drift de peers sem alterar fingerprint ou produto. Evidência: teste falhou antes com peers/peers_count e passou depois; 46 testes operacionais e gates locais aprovados, conforme validation.md.
- [x] 8.2 Fechar inventário de recuperação da tentativa 48540628316, registrar schema, identidades, efeitos e eventual recuperação específica autorizada. Inventário 48541370886 e recuperação autorizada 48543101310 concluíram; recibo recovered_verified, schema 0135, mesmos IDs de API/web, peers conferidos e HTTP 200 posterior. Main preservada; nenhum retry de publish ou encerramento artificial do journal.
- [x] 8.3 Revisar/testar a correção do suporte, executar gates pré-push e preparar branch limitada à task. Diff revisado sem fontes/deps de produto ou segredos; ci_local e OpenSpec strict aprovados. Branch codex/fix-facial-photo-0136-staged-peers; evidências em validation.md.
- [x] 8.4 Enviar branch, confirmar CI verde do SHA enviado e integrar sob autorização após a recuperação da tentativa. PR #545 integrado em `701d3266`; CI push 48825170616 aprovada. A reconciliação do manifesto anterior continua na seção 9.

## 9. Manifesto por revisão de suporte

- [x] 9.1 Isolar a leitura e a criação exclusiva do manifesto por produto/SHA de suporte, mantendo leitura compatível do legado somente para a revisão correspondente. Validar localmente coexistência, preservação dos bytes legados, recusa de segunda preparação, ausência e erro de leitura, divergência de SHA e exigência de manifesto em publicação/recuperação. O exercício das primitivas POSIX faz parte do CI em 9.2.
- [ ] 9.2 Revisar o escopo, validar OpenSpec e gates locais, enviar branch para CI e abrir PR após CI verde. Integração exige autorização própria. A adoção operacional requer nova revisão integrada, CI push e os gates de inventário, preparo e publicação protegidos.

## Workflow follow-up

- Checkpoint: primeira tentativa 48540628316 recusada antes da migration; recuperação autorizada 48543101310 validou schema 0135, originais, peers e HTTP público. O PR #545 foi integrado e validado na main. A publicação 5.2 depende da seleção de manifesto por revisão, validação e novos gates operacionais.

- Proposta aprovada pelo proprietário neste chat após a apresentação dos artefatos. A autorização cobre implementação e testes locais/CI, incluindo a exceção limitada de escritores ativos; não representa autorização de produção.
- A autorização anterior do proprietário cobriu o merge do PR #541. A mensagem de CI verde confirma o checkpoint e não amplia a autorização para host, migration, deploy ou mudanças de disponibilidade.
- Fazer sincronização e arquivamento somente após publicação comprovada e revisão humana, preservando o estado documentado da change de produto `add-tenant-facial-photo-options`.
