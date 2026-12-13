# Validação

## Aprovação e escopo

O proprietário aprovou a implementação e o ensaio do perfil. As mudanças no host e a publicação exigem autorização após inventário e apresentação do plano de impacto. A CI da main que inclui o editor passou no SHA `477e0c3b6acb444b2808e12d845fb95f1e777717`. [CI integrada](https://github.com/conradodeita/markina-gallery/actions/runs/49036030426)

## Provas locais

- A verificação de origem executada contra o histórico real confirmou o delta delimitado do editor. Os testes de contrato recusam drift de produto e recibo de compatibilidade de outro manifesto.
- Os testes sintéticos do publicador exercitam a precedência de API, recusa antes da troca, retomada vinculada ao journal, recusa de recuperação com API compatível ausente e recuperação web com a API compatível retida. O carregador de blobs foi exercitado com Python sem dependências da aplicação.
- Um PostgreSQL 17.11 descartável e sem rede executou o SQL exato de compatibilidade. Benefícios antigos, vazios e nulos foram aceitos. Um benefício com `lock` mudou o resultado para incompatível. O contêiner e seu volume descartável foram removidos.
- Os testes existentes do publicador histórico 0137 e Ruff foram executados junto aos testes do novo perfil. A extração da verificação de recuperação histórica mantém o mesmo contrato de prova e os mesmos requisitos de backup e expansão.

## Evidência ARM64 e gates seguintes

O workflow sintético do PR reconstrói imagens representativas de revisões fixas em runner público e usa PostgreSQL descartável. Exercita as combinações de API e web antes, durante e depois da troca. Os testes funcionais de autorização do proprietário, catálogo e preparação da compra usam fixtures sintéticas; a falha de compatibilidade após um ícone novo é conferida no PostgreSQL.

O gate de publicação exige `compatibility.json` revisado no SHA de suporte, com fingerprint do manifesto preparado, revisão 0137, arquitetura ARM64, hash do recibo da prova e resultado de cada caso de `PROOF_CHECKS`. A preparação protegida gera o manifesto. A prova pública representativa não habilita a publicação. O ensaio dos IDs exatos precisa de um destino privado isolado e de autorização para a preparação e transferência das imagens. A evidência obriga reemitir o inventário de publicação no SHA que a incorpora.

O mesmo ensaio aceita `--private <manifesto> <diretório-de-recibos>` exclusivamente no guest ARM64 dedicado `pyp-credit-editor-lab`, com daemon Docker local e marcador `/etc/pyp-credit-editor-0137-lab`. O operador prepara o PostgreSQL 17 descartável e carrega as quatro imagens por ID no guest, sem volumes, credenciais ou dados do servidor. O ensaio usa rede interna, impede pulls no modo privado e emite os dois recibos somente depois dos testes.

A prova ARM64 representativa passou no SHA `31432e5671a70ac6b8f9d86e6c5f07b2aa9f91b7`. Foram aprovados 24 testes focados, o smoke HTTP das combinações de API e web e a recusa da API antiga para a chave nova. Os mesmos 24 testes passaram localmente com PostgreSQL 17.11. As tarefas 2.1 e 2.2 continuam abertas para a prova dos IDs do manifesto. [Ensaio ARM64](https://github.com/conradodeita/markina-gallery/actions/runs/49041584471)

## Preparo protegido

O preparo de API e frontend terminou com `prepared_verified` no SHA `81ed552f4ffa5e60bfb11de87f9f5029d3c10fed`. O manifesto das quatro imagens foi vinculado ao fingerprint `2d00993841d253e0958d1aef7ffc31147c12cdacc09960b469bda0d4b1e49b41`. Após o preparo, `/healthz`, `/api/health` e `/admin/credits` retornaram HTTP 200. O ensaio privado dos IDs exatos segue pendente de autorização para transferir as imagens. [Execução protegida](https://github.com/conradodeita/markina-gallery/actions/runs/49047766549)

## Ensaio privado dos binários do manifesto

O proprietário autorizou a transferência temporária das imagens de origem e candidatas da API e do frontend, exclusivamente para o ensaio com PostgreSQL sintético. O manifesto preservado foi recalculado e corresponde ao fingerprint do preparo. O guest ARM64 Debian em QEMU usa disco criptografado e daemon Docker exclusivo, executado sob uma distribuição WSL2 dedicada. A fase de preparo baixa somente dependências públicas. A transferência exige reinicialização com saída externa bloqueada, acesso SSH em loopback e conferência dos quatro IDs antes e depois.

As quatro imagens foram transferidas diretamente pelo canal SSH para o guest sem saída externa e conferidas por ID e arquitetura. Na primeira execução completa do conjunto funcional com a API exata, passaram 24 testes em 27min29s. O smoke HTTP encerrou com código 1 antes da emissão do recibo e sem diagnóstico HTTP. A repetição privada foi iniciada com os mesmos IDs, validações e fixtures, ampliando apenas o orçamento de espera HTTP e adicionando diagnóstico. O gate continua pendente até o recibo válido.
A repetição privada passou com os quatro IDs exatos em ARM64 e PostgreSQL 0137 sintético. O recibo de compatibilidade vincula o manifesto e os cinco casos aprovados. O ajuste local ampliou os limites de espera HTTP para a emulação e adicionou diagnóstico.
