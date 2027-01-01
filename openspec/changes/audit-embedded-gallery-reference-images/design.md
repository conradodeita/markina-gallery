# Design

## Context

O inventário do piloto vincula o fingerprint a quatro IDs ativos distintos. Metadados do inventário e o pacote candidato não demonstram o conteúdo das imagens anteriores.

## Goals / Non-Goals

Revisar configuração, histórico e camadas originais no próprio host. Entregar indícios sanitizados, origem declarada e cobertura comprovável. A validação completa de proveniência e a autorização de uma transferência são decisões separadas.

## Decisions

- Oferecer execução manual somente na main e com ambiente GitHub production, grupo de concorrência da publicação, SSH com identidade pinada e código revisado no SHA validado. Usar o inventário protegido vigente, seu fingerprint e os quatro IDs registrados. Revalidar o estado antes e depois da auditoria.
- Processar no host, uma imagem por vez, com `docker image inspect` e o stream local de `docker image save`. Comparar hashes da configuração e dos fluxos descompactados com ID e DiffIDs informados pelo Docker. Nunca extrair arquivos de camadas ou enviar o stream por SSH. Formatos não inspecionáveis, queda de comando e deriva impedem resultado de cobertura completa.
- Procurar um conjunto explícito de padrões em configuração e camadas originais, inclusive conteúdo que camadas posteriores removem. Retornar apenas IDs, contagens, digest de origem quando disponível, indicação de revisão declarada e categorias genéricas. Manter configuração e histórico brutos dentro do processo no host.

## Risks / Trade-offs

A análise por padrões é triagem. Arquivos compactados dentro das camadas e formatos codificados podem ocultar conteúdo. Ausência de indícios não comprova ausência de segredos. Labels e digest informados pelo Docker são pistas para cruzamento com evidência de build, sem atestação independente. Docker fornece as camadas por streaming, mas a operação tem custo de leitura e CPU. O workflow limita a duração e audita uma imagem por vez.
