## Context

A inscrição concluiu com HTTP 200 e criou o tenant e o vínculo de fotógrafo. O domínio raiz só encaminha o portal e as rotas de cadastro. A sessão criada no domínio raiz não autoriza acesso a um subdomínio por transferência de cookie. A preparação do hostname já tem um estado reserved e uma promoção pelo proprietário para ready.

## Decisions

- Manter a etapa de endereço dentro do portal e dar acesso somente à conta autenticada na sessão do cadastro, sem ampliar o roteamento do painel no domínio raiz.
- Reutilizar a normalização, a unicidade, a reserva e o registro de auditoria existentes. Deixar a transição para ready no Console do Proprietário, com reautenticação.
- Exibir o destino de painel apenas quando o endereço da própria conta estiver ready. O navegador autentica novamente no subdomínio pelo fluxo normal. A sessão do domínio raiz não é compartilhada entre hosts.
- Reaproveitar a conta do teste pela sessão original válida. Se essa sessão tiver expirado, a retomada autenticada precisa recuperar o vínculo existente, sem criar outro tenant.

## Publicação protegida

- O inventário SHALL vincular os IDs e hashes da API, frontend e proxy ativos, as duas imagens ARM64 candidatas e as configurações do portal e wildcard. O worker geral SHALL permanecer em execução.
- O proxy candidato SHALL usar aliases privados distintos para API e frontend e preservar todas as diretivas fora dos quatro upstreams previstos. Markina, portal e wildcard SHALL ser transferidos juntos e restauráveis.
- A publicação SHALL confirmar HTTP 200 no endpoint de configuração do cadastro antes e depois. A prova positiva SHALL distinguir o frontend e a API candidatos dos serviços anteriores.
