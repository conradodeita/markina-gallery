# Validação

## Evidência local

- O PR #553 foi integrado em 13/12/2026 no SHA 4bb78032e04232f29687b976841d4d5c2b8f3c67. Os checks obrigatórios do PR estavam verdes no SHA 2a54f1b6.
- Cinco casos focados no PostgreSQL descartável e inventário de ambiente aprovados. A migração recusou contenção em Alembic, preservou o proprietário e inicializou o cadastro fechado. O vínculo manteve o destino e as URLs com um segundo tenant, registrou somente um evento na repetição com o mesmo recibo, rejeitou autorização divergente e reverteu o vínculo na falha de auditoria.
- Os 29 testes unitários do perfil e dos publicadores 0137 passaram em Linux/Python 3.10, sem acesso à produção. Ruff, OpenSpec estrito e validação estrutural do workflow também passaram.
- O novo perfil restringe as fases ao produto integrado, aos artefatos do par ativo e à janela de schema 0137 → 0138. A recuperação requer novo inventário e mantém a expansão. A evidência ARM64 deve corresponder ao manifesto das imagens exatas. O ensaio 0137 anterior comprova seu próprio escopo de produto.

## Inventário preliminar e impacto

A leitura do Oracle mostrou API e web em execução, PostgreSQL 0137, proxy do projeto em loopback 8080 e entrada em markina. A origem principal, o fallback do proprietário e o cadastro fechado foram evidenciados no inventário da change do checkbox. Imagens-base observadas e vinculadas no perfil pela identidade completa local do Docker. Foram identificados o worker geral de backup, os três workers faciais e o worker de ajuste de prévias. A leitura confirmou o diretório da configuração protegida de backup no host. A presença dessa configuração não comprova um backup recente, cuja verificação integra a publicação.

A preparação usa os binários ARM64 atuais como base, aplica somente o código do produto aprovado e o helper da operação e salva os artefatos por identidade. Prepare os artefatos antes da janela de publicação. Durante a janela, o perfil para graciosamente apenas API e escritores do projeto identificados, preserva serviços vizinhos e filas duráveis, verifica a expansão, retoma os workers e valida API/web. A interface pode ficar indisponível durante a drenagem, DDL e troca. A duração real depende da prova com os artefatos exatos e do inventário aprovado.

O vínculo legado tem fingerprint e approval próprios. O operador vincula somente a origem já atendida e identifica o proprietário persistido com uma transação auditada. DNS/TLS e origem pública não exigem modificação para esse vínculo. A abertura pública permanece separada.

## Ensaio com imagens ARM64 exatas

- O PR #554 foi integrado no SHA `b13a0af8570e6011768693ccc41aa33fe26e02c1`. O CI integrado `49126854245`, o inventário protegido `49129460163` e o preparo protegido `49130550288` passaram. O hash canônico do manifesto preparado foi conferido com o fingerprint do preparo.
- O ensaio executou as duas imagens candidatas e as sete imagens anteriores por ID em uma VM ARM64 isolada com PostgreSQL 17.12 e dados sintéticos. A expansão 0137 → 0138 manteve o cadastro fechado. A API candidata respondeu HTTP 200 em `/health` e 404 na configuração do cadastro. A web candidata respondeu 200 na raiz e em `/admin/settings`.
- A API anterior leu o schema expandido. Os cinco workers anteriores leram o schema e completaram um ciclo com filas vazias. O ensaio cobre inicialização e compatibilidade com o schema, dentro desse cenário sintético sem tarefas de clientes.
- A API candidata respondeu com a web anterior. A recuperação recolocou API e web anteriores mantendo o schema 0138. O vínculo explícito preservou o roteamento sintético do proprietário com um segundo tenant.
- `compatibility.json` vincula as seis verificações ao SHA do produto e ao manifesto exato. O recibo sanitizado e os logs ficam no ambiente de ensaio. Preservar a VM, o ambiente e os artefatos após o deploy até instrução expressa do proprietário.

## Pendências do perfil

1. Integrar a evidência após revisão, mantendo os blobs que identificam os artefatos.
2. Após o CI integrado, obter inventário protegido atualizado e comparar imagens, portas, estado e revisão. Apresentar fingerprint, risco, duração estimada e recuperação ao proprietário.
3. Obter autorização de publicação vinculada ao fingerprint vigente. O vínculo tem recibo e aprovação próprios.
