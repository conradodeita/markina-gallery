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

Complemento de implementação aprovado no escopo de preservação: o preparo da API adiciona somente os três módulos revisados e o pacote operacional à imagem efetiva, sem instalar dependências; o build da web parte da imagem Node/OS efetiva e usa `npm ci --include=dev` apenas no estágio de compilação. A imagem web de entrada fica fixada em `sha256:eb2dd415e427d784d242445590bca6890cdac5242bd10d43ef99fc3d91925f74`, vinculada ao inventário protegido `48156515168` e à publicação `48157032539`, produto `b24e76e02c85627437686b3ce0298053af61b34e`. A árvore Git `frontend` desse produto é idêntica à de `a663605a`, base da implementação. Essa comparação e o digest de publicação fornecem proveniência além da label da imagem. Outra imagem/fonte de entrada exige reconciliação, sem atualização automática do pin. O inventário real ainda não foi executado.

A recuperação verifica preferências antes de tocar serviços e novamente depois da parada graciosa da API candidata, com recusa de escritor adicional. Se uma gravação admitida durante a parada desligou uma preferência, retoma o mesmo candidato e recusa o retorno à API antiga. Não altera o valor da preferência nem deixa a API antiga ignorá-la.

O compilador transitório da web tem teto de 1 CPU, 2 GiB sem swap adicional, 256 PIDs e diretório temporário próprio; probes têm 0,5 CPU/512 MiB. O preparo exige ao menos 8 GiB livres observados no filesystem de estado. Esses limites valem somente para processos descartáveis de preparo, sem editar limites dos serviços ativos. A compilação usa rede para o lockfile npm; montagem final das imagens e probes não usam rede. O inventário/preparo real precisa confirmar a folga e medir a execução sob esses limites antes de solicitar a publicação.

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

### Seleção de manifesto por revisão de suporte

O arquivo legado usa apenas o produto no nome e vincula a primeira preparação à sua revisão de suporte. A tentativa foi recuperada e o PR #545 passou na main. O proprietário aprovou preparar a correção local de seleção por revisão.

Ler primeiro o arquivo com nome composto de produto e SHA completo de suporte. Conferir o conteúdo com o contrato existente e exigir correspondência com a revisão solicitada. Só na ausência desse caminho consultar o arquivo legado. Um legado válido de outra revisão equivale à ausência de manifesto para a revisão solicitada. Um legado válido da mesma revisão pode continuar sendo lido sem cópia, renomeação ou alteração dos bytes. Arquivo ilegível, inseguro ou inválido recusa a operação. Usar o acesso privado existente, sem seguir links, e distinguir ausência de erro de leitura.

Gravar exclusivamente no caminho da revisão após build e revalidação, usando a criação exclusiva e a trava existentes. O primeiro preparo da revisão precisa obter inventário novo e cumprir os controles de tags, espaço, SHA, CI e aprovação. Publicação e recuperação continuam exigindo seus próprios fingerprints e manifesto da revisão autorizada. O contrato do manifesto e os fingerprints existentes ficam preservados. A recuperação antiga permanece vinculada à sua própria revisão e ao journal correspondente.

### Recusa da primeira publicação e candidatos parados

A publicação `48540628316` recusou com campos `peers` e `peers_count` na fronteira revalidation. Inspeção do fluxo revelou que publish cria e valida os dois candidatos, mas expand chama revalidate após backup sem encaminhar seus IDs; os dois candidatos parados passam a integrar os peers dessa conferência. Essa fronteira antecede a chamada de migration no código. Não transformar a ordem do código em prova do schema remoto: inventário de recuperação `48541370886` foi encaminhado somente leitura, antes de qualquer repetição/recuperação mutável.

Correção local proposta no mesmo contrato de preservação: encaminhar exclusivamente as identidades retornadas pela criação validada dos candidatos durante a expansão e repetir sua verificação de imagem/configuração/rede/marker/estado created antes de excluí-las da projeção de peers. Não excluir containers por padrão de nome ou label, não alterar o plano aprovado e não ignorar candidatos adicionais ou drift de terceiros. Ensaiar a sequência inteira com projeções reais de inventário, além da recusa de candidato alterado/extra e de peers modificados. Antes de integrar outra revisão na main, resolver a tentativa pendente pelo inventário/gate próprios; o journal atual fixa o SHA anterior.

A correção foi implementada e validada localmente conforme validation.md. O inventário de recuperação concluiu: schema 0135, candidatos parados, nenhuma migration verificada, estado/configuração dos originais iguais à amostra anterior e peers conferidos. O proprietário autorizou `recovery-plan.md`; recuperação `48543101310` concluiu com recovered_verified, schema 0135 e IDs originais. A seleção de manifesto por produto fixa o suporte antigo e impede outro suporte/preparo: preservar o manifesto e exigir reconciliação explícita antes de nova publicação, sem adoção, exclusão ou alteração silenciosa do pin.

### Diagnóstico da recusa do preparo

Inventário diagnóstico `48526751686` aprovado: API/web continuam com os mesmos IDs, imagens, configuração, estado e redes do inventário anterior; schema e binding do backup também iguais. O hash dos 91 peers difere, além do SHA de suporte atualizado. Sem amostras individuais históricas, não é possível nomear o peer ou campo que mudou naquela execução. Foram observadas as duas tags antigas, API `f8d00ae62d44` e web `711c935414d5`, sem manifesto. Nenhuma das imagens foi ativada em API/web.

A checagem de tag ocupada do preparo original está depois da compilação. Uma repetição com as mesmas tags recusaria, mas poderia desperdiçar trabalho de compilação antes dessa recusa. Ajuste local restrito ao suporte: referências candidatas passam a incluir produto e SHA de suporte completos; as duas vagas são conferidas antes de probes, marcações de base ou compilação. Outra revisão pode produzir candidatos separados; repetir a mesma revisão com tag ocupada continua recusado. Preservar todas as imagens anteriores, sem adoção/reutilização/remoção automática. O inventário observa separadamente tags legadas e tags da revisão atual. Isso elimina a colisão comprovada de nomes, não explica nem afrouxa a divergência histórica dos peers. Novo preparo permanece condicionado a inventário/fingerprint atual aprovados.

A execução `48460572148` recusou com `inventory_changed`, sem fase ou campos alterados no recibo. O código usa o mesmo motivo em duas fronteiras: amostras consecutivas do coletor e revalidação após preparo. O log disponível não permite determinar a origem nem confirmar se foram criadas imagens parciais. Delimitação: operation prepare não alcança Alembic, parada ou troca de serviços; não declarar estado atual de saúde sem inventário novo. Não repetir o preparo nem excluir artefatos para contornar a recusa.

Correção de diagnóstico no escopo do publicador: preservar comparação/fingerprint e emitirem-se somente marcadores fixos de fase, nomes de campos de um vocabulário fechado e hashes/contagens para divergências. Nenhum valor de ambiente, configuração, nome de terceiro, SQL, payload, exceção privada ou fonte entra nos logs. O inventário somente leitura deve informar a presença das tags exatas de candidatos e metadados mínimos para avaliar preparo parcial, sem adotá-los ou permitir reutilização automática. Validar proteção de segredos e recusa de drift real em testes locais antes de novo inventário protegido.

Proposta aprovada pelo proprietário após a apresentação dos artefatos, para implementação e testes locais/CI. A exceção estreita de migration com escritores ativos integra essa aprovação de desenho. Os valores concretos de timeout/pausa dependem do ensaio local, devem caber no contrato e voltarão no plano de execução, sem autorização operacional presumida. Eventual pausa de API/web só será aceita operacionalmente após medida e autorização próprias.
