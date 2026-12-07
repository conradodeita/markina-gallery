# Proposal

## Why

O proprietário autorizou adequar o canal para publicar exclusivamente o frontend dos quatro ajustes do PR #517. O canal web-only histórico fixa Composes antigos e o canal atual de carteira substitui API/web conjuntamente; nenhum pode ser executado como atalho para esta janela.

## What Changes

- Preparar imagem web ARM64 imutável da revisão de produto integrada e com CI verde, separada da revisão de suporte.
- Inventariar o runtime real sem modificar serviços; vincular origem, candidata, peers e configuração a fingerprint próprio.
- Publicar somente web, sob lock comum e aprovação protegida; preservar API, banco, carteira, workers, proxy, volumes, configuração e recursos de terceiros.
- Reutilizar primitivas existentes de modelagem, troca e journal; recuperação própria restaura o contêiner web anterior por ID, sem recriar dependências ou restaurar banco.

## Capabilities

### Modified Capabilities

- `deployment-operations`: publicação protegida web-only compatível com runtime 0134 e recuperação vinculada a identidades.

## Impact

Scripts de suporte, workflow manual e testes de contrato focados. Não muda código produto, schema, credenciais ou perfil de carteira. Base `5aa169b3`, CI `47729167843` verde; web vigente `3736dc41facd`, API `9d3fc8d00c37`, ambas saudáveis. Endereço `markina.pickyourpic.com.br`, listener `127.0.0.1:8080`, sem novas portas/DNS/certificados. Pode haver breve indisponibilidade da web; nenhum outro serviço é parado. Não ampliar testes de produto já válidos. Preservar original e imagem anterior, registrar efeitos e recusar estado incerto. O pedido “prossiga” de 07/12/2026 autoriza esta adequação, sem remover revisão protegida do ambiente production.
