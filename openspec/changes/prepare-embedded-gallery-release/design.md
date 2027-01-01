# Design

## Context

O gate API/web rejeita o candidato. Os operadores existentes têm escopos históricos próprios.

## Goals / Non-Goals

Construir e conferir artefatos em runner descartável. Obter aprovação protegida sem conexão ao destino. A promoção, escrita de configuração e migration remota precisam de um operador próprio e ficam fora desta preparação.

## Decisions

- Usar um runner ARM64 para preparar as imagens existentes de API, web, worker e migrate. Validar a configuração Nginx com a imagem do Compose e gerar SQL offline de 0138 para 0139.
- Usar uma única transportação do pacote com manifesto SHA-256 que cubra os payloads. Conferir a composição e a versão no job protegido.
- Vincular a aprovação a uma execução de preparação bem-sucedida na main, ao CI verde do SHA exato, ao hash do manifesto e ao fingerprint do inventário aprovado. O recibo não executa o release.
- Preparar localmente um coletor limitado à topologia do último release verificado. Usar nomes e arquivos explicitamente delimitados, consultar o banco pela API ativa em transação somente leitura e publicar apenas metadados e hashes. Não embutir acesso ao host no script; a revisão do canal protegido deve preceder a execução remota. O coletor recusa topologia diferente em vez de sondar outros projetos.

## Risks / Trade-offs

A topologia ativa, a rota de instalação do proxy e a prova de compatibilidade com o runtime anterior dependem de inventário autorizado. A ABI e o schema de destino precisam ser confirmados antes de homologar o operador de promoção.
