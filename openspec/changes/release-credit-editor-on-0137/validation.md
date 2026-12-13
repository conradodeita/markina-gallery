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
