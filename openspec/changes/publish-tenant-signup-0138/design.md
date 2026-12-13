# Design

## Context

O PR #553 está pronto para revisão no SHA `2a54f1b6`. Sua CI `49118633519` aprovou backend, frontend, OpenSpec, Gitleaks e imagens AMD64/ARM64. A produção está na 0137 e a observação HTTPS mostrou saúde em markina (200), configuração de cadastro em markina fechada (404) e portal público no domínio raiz ainda sem rota (404). O inventário anterior em `control-public-tenant-signup/validation.md` registrou proxy em loopback 8080, origem principal markina e o endereço do proprietário resolvido pelo fallback.

`tenant_for_host` deixa de usar o fallback com mais de um tenant ativo. A reserva de subdomínio para fotógrafos guarda o prefixo `markina` e a ação comum do console recusa atuar no próprio tenant do proprietário. Os publicadores 0137 têm verificações de origem, revisão e escopo fixas.

## Goals / Non-Goals

- Tornar o checkbox publicável com cadastro fechado, preservando os acessos atuais.
- Vincular o endereço existente pelo canal restrito, sem introduzir uma rota administrativa de edição genérica de host.
- Preservar a aprovação separada das etapas de produção e deixar o piloto e a abertura pública nas changes vigentes.

## Decisions

1. Definir um perfil de publicação com fases identificáveis de inventário, preparo, aplicação e verificação. Reusar o canal SSH restrito, o lock, o journal, o armazenamento protegido de artefatos e as verificações de imagem compatíveis dos fluxos anteriores. Manter os perfis históricos pinados. Usar a CI do SHA integrado como pré-condição e comparar fonte, revisão, par API/web, proveniência e ambiente no inventário. Atualizar o inventário antes de qualquer autorização operacional se o destino ou os artefatos mudarem.
2. Ensaiar com PostgreSQL 0137 descartável e artefatos compatíveis, aplicando somente 0138 e verificando cadastro fechado, saúde, leitura com API anterior e recuperação com schema expandido. Manter o comportamento de drenagem e parada restrita de escritores exigido pela spec de deploy. Medir eventual indisponibilidade e apresentar o impacto ao proprietário antes da janela. Preservar filas, Nginx, Evolution, volumes e projetos vizinhos. Identificar os workers que precisam parar temporariamente e reutilizar seus artefatos se compatíveis. Recuperação preserva os dados, a auditoria e a expansão do banco.
3. Preparar uma suboperação com inventário e autorização próprios para o endereço legado. Derivar o hostname da origem HTTPS principal e validar o alvo exato `markina.pickyourpic.com.br`. Com lock do tenant e transação curta, verificar proprietário persistido, vínculo administrativo, tenant ativo e resolução prévia do endereço para o mesmo tenant. Exigir unicidade e estado inicial esperado. Persistir `canonical_host` e estado `ready` juntos. Gravar AuditEvent com ação exclusiva do vínculo, tenant e referência opaca à aprovação na mesma transação. Registrar no journal do canal o fingerprint, o alvo, a origem e a referência à aprovação. Em retomada, a combinação de vínculo e evento confirma o commit antes de escrever o recibo final. Impedir execução se o cadastro já estiver ativo, se houver conflito ou se o endereço tiver mudado. Reexecutar somente para conferir o resultado já registrado quando a identidade for idêntica.
4. Conferir, em ambiente sintético, o mesmo destino para links de compras e galerias antes e depois do vínculo e isolamento de um segundo tenant. A leitura HTTPS verifica as rotas públicas existentes sem abrir galerias reais. Em produção, a verificação de aceite deve usar as provas sintéticas e a saúde da rota aprovada. Manter a origem atual e preservar autenticação, cookies e URLs.
5. Após o vínculo, manter cadastro e recuperação fechados até o aceite das verificações pré-tenants. Reaproveitar a CI, testes de 0138, evidências do piloto 7.2 e 8.2c, backup/restore e arquivo frio já aceitos nos seus escopos. Confirmar as lacunas do gate 8.3 e da recuperação comercial 3.7c antes da abertura. Usar o domínio raiz para ingresso somente depois de ele estar roteado e autorizado. SMTP, Turnstile, retenção e recuperação produtivos seguem o ensaio específico.

## Risks / Trade-offs

- A janela de migração pode interromper requisições enquanto os escritores do projeto são drenados. Duração, recusa por contenção e recuperação precisam de evidência proporcional à nova transição.
- Retirar o vínculo explícito depois que outro tenant estiver ativo deixaria o endereço sem destino. Qualquer reversão do vínculo exige novo inventário, prova de resolução anterior restaurável e aprovação própria.
- Um teste local de roteamento com o modelo atual comprova o contrato lógico. Ele não comprova TLS wildcard, SMTP real ou as imagens em produção.
