# Design

## Context

Ver `proposal.md` para motivação e delta de `deployment-operations` para o contrato. O PR #541 está integrado em `a5afe4a7c166844be395d167cbe0c8aa18c974d7`, com [CI push 48435334013 aprovada](https://github.com/conradodeita/markina-gallery/actions/runs/48435334013). O classificador dessa execução confirmou `release_scope=protected`; todos os jobs de publicação ficaram `skipped`. A implementação de produto permanece com 8/8 tarefas concluídas em `add-tenant-facial-photo-options`.

O último recibo de publicação facial consultado é [48330555199](https://github.com/conradodeita/markina-gallery/actions/runs/48330555199), produto `6c38d9180dd61b6252b735d2108eabac1f75132c`, schema 0135. A API e os três consumidores faciais foram corrigidos nessa publicação; API/web não compartilham necessariamente a mesma revisão efetiva. O worker RawTherapee preservou 0,5 CPU/768 MiB. São fatos históricos documentados em `stabilize-indexed-region-search-concurrency/publication.md`, não um inventário atual do host.

Referência histórica de entrada: `https://markina.pickyourpic.com.br`, projeto `markina-gallery`, host `clearbudget-vnic`, proxy `127.0.0.1:8080`. Portas, domínio, containers e imagens precisam de confirmação protegida atual. Nenhum acesso remoto foi executado nesta preparação.

## Goals / Non-Goals

**Goals:** publicar exclusivamente os interruptores sem regressão do runtime efetivo e sem interromper consumidores ou buscas admitidas; tornar recusas e recuperação verificáveis.

**Non-Goals:** disponibilidade contínua presumida de API/web, alteração de arquitetura de tráfego, reinício de worker, recalibração facial, atualização de dependências ou uso de produção como ambiente de ensaio.

## Decisions

1. **Exceção explícita, não relaxamento genérico.** A spec consolidada exige parada de escritores antes de migrations e trata a parada graciosa do worker. Os dois requisitos recebem exceção somente para 0135 → 0136, sujeita à revisão do proprietário. Replicar uma parada genérica arriscaria interromper as buscas; ignorar a regra sem delta ocultaria uma decisão de arquitetura. Antes dessa revisão não implementar nem executar o canal.

2. **Compatibilidade pelos runtimes efetivos.** Inventariar imagens/fontes de API/web e consumidores, incluindo as correções faciais publicadas. Ensaiar em PostgreSQL sintético a expansão com leitores/escritores e processamento durável ativos, usando código antigo e novo. Conferir inicialização, saúde, retomada e execução repetida dos consumidores no schema expandido. Labels históricas e testes apenas do ORM novo não provam essa compatibilidade. Divergência material bloqueia a publicação, sem forçar mudança de motor ou worker.

3. **Expansão pequena e transacional.** Fixar revisão anterior/destino e SHA-256 do arquivo de migration existente. Usar um processo de migration isolado, sem portas, com autorização mínima e limites explícitos de lock/statement na conexão/transação efetiva do DDL. Registrar valores medidos, cobertura de rollback e duração máxima antes de pedir execução remota. Recusar schema inesperado e remover qualquer tentativa automática persistente. Não matar sessões nem usar `stamp` ou downgrade para contornar falhas.

4. **Publicador dedicado com reuso delimitado.** Reusar identidade, lock global, journal e verificação de backup existentes onde os contratos coincidirem. Não alterar os fluxos fixados em 0135 para aceitar qualquer schema. O novo canal só aceita SHA integrado e CI push verde, prova dos artefatos ARM64 e fingerprint do inventário aprovado. Separar inventário somente leitura, preparo de imagens, publicação e recuperação. Preparo remoto também cria artefatos no host e exige autorização própria.

5. **Trocar somente API/web.** Conferir candidatos antes da primeira parada e revalidar identidades sob lock; reter originais. Provar que o empacotamento preserva código facial, modelos, dependências e correções atuais. Não assumir que um build completo da main equivale ao runtime instalado. Manter identidades, limites, redes e mounts dos demais consumidores. Recarga restrita do nginx da própria aplicação somente se necessária e já prevista no plano aprovado. Não criar nova porta/subdomínio ou alterar proxy compartilhado.

6. **Impacto de interface explícito.** A estratégia vigente pode pausar API/web; medir encerramento gracioso e troca em ambiente sintético. Não interromper requisição em andamento nem enviar SIGKILL após timeout. O ensaio precisa comprovar conclusão pelo mesmo worker e retomada do resultado após troca da API. Se a disponibilidade exigida não puder ser atendida, bloquear a execução e apresentar a limitação; não inventar blue-green, novos upstreams ou janela de manutenção sem decisão própria.

7. **Recuperar aplicação, preservar expansão.** Provar antecipadamente a API/web anteriores sobre 0136. Manter inicialmente as duas preferências verdadeiras, sem escrita de preferências pelo publicador. Depois de uma preferência restrita ser salva, API anterior não implementa essa restrição: bloquear recuperação automática para esse binário e exigir diagnóstico/revisão. O journal precisa distinguir expansão não iniciada, abortada, concluída, troca parcial e identidade incerta, inclusive resposta perdida após efeito.

## Risks / Trade-offs

- [DDL espera o tenant e atrasa outras transações] → lock timeout curto, limite de duração, teste de contenção e falha sem retry persistente; a expansão não é isenta de locks.
- [Regressão de runtime distribuído com versões diferentes] → comparação das fontes/imagens efetivas e ensaio antigo/novo, sem atualização de workers como atalho.
- [Pausa de API/web perceptível] → medida e aprovação explícita; preservação de processamento não equivale a disponibilidade contínua da interface.
- [Backup ou recuperação não verificável] → bloquear antes da expansão; seguir o mecanismo global existente com snapshot consistente verificável, sem parar consumidores, restaurar dados ou limpar snapshots.
- [CI histórica tomada como prova de produção] → reutilizar a CI do produto enquanto código/deps não mudarem, mas testar separadamente publicador e transição; registrar limitações e recibos atuais.

## Migration Plan

1. Aprovar este plano para implementação local, incluindo a exceção restrita de escritores ativos. Essa aprovação não autoriza nenhuma operação no host.
2. Implementar e ensaiar canal, compatibilidade, contenção, falhas/recuperação e preservação de peers com dados sintéticos. Revisar e integrar suporte operacional via PR com CI verde e autorização de merge.
3. Pedir autorização específica para inventário/preparo remoto pelo ambiente protegido. Atualizar serviços, SHAs/imagens, schema, portas/domínio, filas agregadas, bloqueios, backup e fingerprints, sem PII nem biometria nos logs.
4. Apresentar inventário atual, artefatos exatos, limites medidos, pausa prevista, prova de recuperação e plano de impacto restrito. Somente depois obter autorização específica para expansão/troca.
5. Revalidar sob lock; verificar backup consistente; aplicar somente 0136; trocar somente API/web. Não parar, recriar ou sinalizar workers, não modificar filas nem preferências.
6. Verificar schema, peers, saúde, HTTPS, comportamento autenticado permitido e journal. Aceite real pelo proprietário separado; não gerar busca biométrica real automaticamente. Sincronização e arquivamento somente após revisão humana e publicação comprovada.

## Review Status

Proposta não aprovada; implementação operacional não iniciada. Pendências de decisão: aceite da exceção estreita de migration com escritores ativos e do limite de disponibilidade de API/web. Os valores concretos de timeout/pausa dependem do ensaio local, devem caber no contrato e voltarão no plano de execução, sem autorização operacional presumida.
