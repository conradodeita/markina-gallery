# Design

## Context

O inventário do piloto vincula o fingerprint a quatro IDs ativos distintos. Metadados do inventário e o pacote candidato não demonstram o conteúdo das imagens anteriores.

## Goals / Non-Goals

Revisar configuração, histórico e camadas originais no próprio host. Entregar indícios sanitizados, origem declarada e cobertura comprovável. A validação completa de proveniência e a autorização de uma transferência são decisões separadas.

## Decisions

- Oferecer execução manual somente na main e com ambiente GitHub production, grupo de concorrência da publicação, SSH com identidade pinada e código revisado no SHA validado. Usar o inventário protegido vigente, seu fingerprint e os quatro IDs registrados. Revalidar o estado antes e depois da auditoria.
- Processar no host, uma imagem por vez, com `docker image inspect` e leitura do armazenamento clássico overlay2. Ler a configuração existente e reconstituir em memória os fluxos originais por tar-split, comparando hashes com o ID e DiffIDs informados pelo Docker. Restringir abertura a arquivos regulares do armazenamento da imagem, sem seguir links simbólicos nem elevar privilégios. Armazenamento incompatível, leitura sem permissão, conteúdo incompleto e deriva impedem resultado de cobertura completa.
- Procurar um conjunto explícito de padrões em configuração e camadas originais, inclusive conteúdo que camadas posteriores removem. Retornar apenas IDs, contagens, digest de origem quando disponível, indicação de revisão declarada e categorias genéricas. Manter configuração e histórico brutos dentro do processo no host.

## Risks / Trade-offs

A análise por padrões é triagem. Arquivos compactados dentro das camadas e formatos codificados podem ocultar conteúdo. Ausência de indícios não comprova ausência de segredos. Labels e digest informados pelo Docker são pistas para cruzamento com evidência de build, sem atestação independente. A operação tem custo de leitura e CPU. A exportação clássica do Docker pode criar arquivos temporários no daemon e não é usada pela auditoria. O workflow limita a duração e audita uma imagem por vez.
