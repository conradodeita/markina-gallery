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

## Pendências do perfil

1. Obter CI e revisão do perfil integrado. Abrir inventário protegido usando esse SHA e confrontar a revisão, portas, configuração do host e imagens originais. O inventário preliminar não autoriza build, escrita, migração ou deploy.
2. Com aprovação de preparo vinculada ao inventário, construir as imagens exatas e isolar a prova no ambiente ARM64 autorizado. Reutilizar a evidência funcional do #553 e a prova local de migração. Na prova exata, cobrir expansão fechada, API anterior no schema novo, retorno dos workers anteriores, API nova com web anterior, recuperação no schema expandido e preservação do roteamento pelo vínculo.
3. Persistir `compatibility.json` desta change com `product`, hash da forma canônica do `manifest`, `architecture` com valor `arm64`, SHA-256 do recibo sanitizado em `receipt` e as seis confirmações de `CHECKS` do perfil. A apresentação desse recibo depende da execução real. Integrar sem mudar o perfil nem os blobs que identificam os artefatos.
4. Apresentar inventário atualizado, duração, risco e recuperação ao proprietário. A autorização de publicação deve corresponder ao fingerprint vigente. O vínculo tem seu próprio recibo e aprovação. Nenhuma operação produtiva foi disparada durante esta implementação.
