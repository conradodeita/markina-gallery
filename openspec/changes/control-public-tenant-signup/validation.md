# Validação do controle de cadastro

## Implementação e regressões focadas

- **Backend** — 83 testes aprovados em PostgreSQL 17.11 descartável, cobrindo cadastro, Turnstile, autorização do console e migration, inclusive fechamento antes e depois do commit de um cadastro concorrente. Quatro testes do controle aprovados também no SQLite. A recuperação por e-mail foi testada com outbox sintética e o cadastro fechado. Nenhum e-mail foi enviado.
- **Banco** — Upgrade aditivo 0137 → 0138, registro inicial fechado, recusa de ID fora do singleton, downgrade sem histórico e bloqueio de downgrade após uma mudança auditada. O código anterior da API do editor 0137, inalterado no recorte entre o produto publicado e a base da prova, leu tenant, proprietário e carteira no schema expandido. O smoke SQL offline da CI preserva as provas históricas e inclui o novo head.
- **Frontend** — 60 regressões focadas aprovadas em Configurações, cadastro e entrada, incluindo visibilidade, confirmação, gravação, recarga e fechamento. Build de produção, typecheck e lint dos arquivos alterados aprovados. A execução global de lint observou avisos preexistentes fora deste recorte.
- **Escopo** — OpenSpec estrito e Ruff nos arquivos modificados aprovados. A revisão reaproveitou as provas existentes de tenant e não exigiu reexecução do ensaio ARM64 do catálogo, exercício histórico do Workspace aposentado ou ensaio de backup amplo.

## Compatibilidade encontrada pela CI

A execução [49115559146](https://github.com/conradodeita/markina-gallery/actions/runs/49115559146) aprovou frontend, lint do backend, OpenSpec, Gitleaks e imagens AMD64/ARM64. Os shards de backend apontaram inventários explícitos que precisavam incluir o singleton global e fixtures que ainda tratavam 0137 como head. A correção preserva a configuração na limpeza e no reset, classifica a relação como global para recuperação seletiva e atualiza a revisão dos demos locais. As provas históricas montam apenas os ancestrais da revisão aprovada para cada executor. As travas dos publicadores históricos continuam rejeitando o grafo atual.

As regressões direcionadas do ajuste passaram em PostgreSQL descartável, incluindo limpeza, reset do proprietário, contratos de migração 0135–0137, promoção para 0138 e continuidade de buscas faciais já reivindicadas. A prova facial usa NumPy na mesma versão da CI. Os skips condicionais locais não foram contados como aprovações.

## Prontidão operacional observada em 13/12/2026

Leitura da produção existente no Oracle, sem escrita. O esquema ativo era 0137. O proxy do projeto continuava em 127.0.0.1:8080 e a API em markina estava saudável. A interface do portal respondeu 200 em `markina.pickyourpic.com.br/photographer-signup` e 404 no domínio raiz. A API pública de configuração retornou 404 em markina. A leitura da configuração reportou SMTP pronto, com Turnstile, envio do OTP e retenção do cadastro desligados. O domínio raiz ainda não estava na lista de origens adicionais da API. O status configuracional do SMTP não comprova entrega de e-mail.

A conta proprietária não tinha host canônico explícito. Seu endereço atual resolvia pelo fallback de conta única. Como esse fallback deixa de funcionar com um segundo tenant ativo, o código exige uma vinculação explícita e ativa antes da abertura. A reserva comum impede o prefixo legado `markina` e a ativação pelo console impede atuação sobre a própria conta do proprietário. A próxima fase precisa de um procedimento protegido para vincular o endereço existente ao mesmo tenant, com verificação de links públicos antes da abertura. Uma reserva genérica ou troca do domínio principal pode interromper o fluxo legado.

| Gate | Evidência reutilizável | Lacuna para abertura |
| --- | --- | --- |
| Ingresso, carteira e isolamento | `add-photographer-signup-portal/validation.md` e `add-small-multi-photographer-pilot/tasks.md` 7.2 e 8.2c | Uma jornada sintética no ingresso aprovado após ativação controlada dos canais |
| Ingresso HTTPS do tenant | `enable-tenant-subdomain-ingress/tasks.md` 3.2 comprova o DNS wildcard no contexto registrado | Vincular o endereço legado, comprovar TLS e rota efetiva sem fallback cruzado, e confirmar a origem HTTPS escolhida para o cadastro |
| Turnstile, e-mail e retenção | Testes anteriores de OTP cifrado, expiração e validação do desafio | Configurar os canais autorizados e observar em uma jornada sintética o recebimento de OTP e a recuperação, verificando o worker de retenção sem enviar a clientes reais |
| Backup e arquivo frio | Evidências vigentes em `prove-open-source-backup-and-recovery`, `add-open-source-global-postgresql-backup` e `add-gallery-media-archive` | Reconciliar backup, readback, restauração e recuperação da mídia sintética com os requisitos R14 da task 8.3. Usar o canal operacional vigente. O runtime de backup anterior foi aposentado e seu ensaio não deve ser repetido |
| Recuperação seletiva | A prova local com dois tenants já foi registrada na task 3.7 | A execução protegida da task 3.7c segue sem aceite comprovado no repositório e é exigida antes da abertura comercial |

## Sequência de publicação a preparar

1. Integrar o candidato com CI do SHA exato e revisão. Preparar o canal protegido para a migração aditiva 0137 → 0138, com inventário/fingerprint atualizado e autorização da publicação. Os publicadores anteriores pinados em 0137 continuam reservados à sua janela original.
2. Manter as autorizações de cadastro e recuperação desligadas e o checkbox desmarcado durante a atualização. Aplicar somente a expansão 0138 e validar saúde, rotas do proprietário e configuração fechada. Se houver regressão, fechar o ingresso no runtime, se aplicável, e restaurar os artefatos anteriores pelo fluxo protegido, preservando a expansão 0138, o histórico e todas as contas existentes.
3. Com autorização operacional separada, preservar o endereço canônico do proprietário, comprovar a rota HTTPS escolhida e configurar Turnstile, SMTP, recuperação e retenção. Reaproveitar os recibos aceitos para as demais dependências da abertura. Confirmar o próprio endereço do proprietário com mais de um tenant em ambiente sintético antes de admitir tráfego público.
4. Após revisão do inventário e autorização específica, executar a prova sintética mínima, fechar o cadastro após a prova e pedir aceite explícito do estado para abertura geral. Nenhum deploy, cadastro, DNS, segredo ou dado de produção foi alterado por esta change durante a implementação local.
