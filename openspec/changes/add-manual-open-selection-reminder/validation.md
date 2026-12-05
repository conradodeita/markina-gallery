# Validação — 05/12/2026

## Resultado local

Implementado o evento `open_selection_reminder` sobre NotificationSetting/Event/Delivery existentes, sem migration ou novo transporte. Defaults dos dois canais são false. Os sete eventos anteriores preservam ordem, templates, flags e comportamento; a API agora retorna oito eventos. O card novo aceita `numero_fotos` e `url_carrinho` nos dois canais e orienta o envio individual em Vendas e pagamentos.

Preparação/confirmação/consulta de recibo usam `/admin/clients/{client_id}/selections/{gallery_id}/reminder`. A confirmação envia somente intenção/fingerprint; quantidade, texto, canais e URL não vêm do navegador. O servidor gera URL HTTPS canônica, mantém login/OTP existentes e direciona o push a `/library/cart`. Não gera token de acesso nem envia no ciclo HTTP. Lock do cliente e configuração, snapshot, event_key e auditoria impedem repetição da mesma intenção e recusam seleção/configuração divergentes. O worker revalida seleção, acesso, origem, canal, inscrição/sessão ou telefone verificado antes do transporte.

As respostas privadas de preparação/confirmação/recibo usam `Cache-Control: private, no-store`; o fetch da UI também usa `cache: no-store`. Asserções nos testes de API protegem esse contrato, evitando reutilização de prévia privada ou desatualizada.

O recibo distingue fila, processamento, aceite pelo canal, falha, cancelamento, expiração e resultado incerto. A UI preserva a intenção ao retomar após resposta perdida, inclusive ao fechar/reabrir a confirmação nesta navegação. Uma nova intenção é uma ação manual explícita, não retry automático de WhatsApp incerto. As intenções desta tela não são armazenadas no navegador depois de recarregar a página; os eventos/entregas e a auditoria continuam persistidos no servidor.

## Testes e evidências

- Execução ampliada: **86 testes backend passaram**, com três casos existentes de concorrência ignorados por exigirem PostgreSQL. Incluiu configurações/eventos/delivery/pagamentos/readiness/transporte por Tenant e filtros financeiros. O ambiente sintético foi alinhado a development, como exigem as fixtures de transporte; a primeira tentativa em test havia divergência de ambiente da chave TOTP da própria fixture, sem alteração do contrato de segurança do produto.
- Módulo novo: **17 testes** para envio individual, defaults, quantidade e URL, idempotência, revalidação de seleção/configuração/host/acesso, isolamento A/B, ausência de canal, push sem WhatsApp, bloqueio por gate, recibo após conclusão, URLs inválidas, galeria canônica SaaS e cancelamento/aceite no worker. Aceite usa adapter Mock na fronteira externa, sem rede/provedor real.
- Configurações: **15 testes passaram novamente** após incluir exemplos preenchidos das duas variáveis na prévia da API. Os resultados acima se sobrepõem; não somar como testes únicos.
- PostgreSQL 17.11 descartável: **26 contratos de transporte passaram**, incluindo as três corridas ignoradas no SQLite. A primeira execução do teste novo foi corretamente recusada porque faltava ativar o gate somente na fixture PostgreSQL. Após declarar esse input sintético, o teste novo passou no run local **0bf065d02608479e93b80adff137c3a3**: duas confirmações concorrentes criaram um evento/uma entrega; remoção da seleção sob o lock do cliente bloqueou a outra confirmação. Recibo de cleanup verificado, sem portas publicadas ou produção; banco/container e executor exclusivos removidos por identidade/label. Nenhuma constante/gate operacional foi relaxada.
- Frontend: **41 testes em três módulos passaram** (configuração, dashboard e ação individual). Incluem cancelar sem POST, ausência de canal, duplo clique e retomar a mesma intenção após perda da resposta. Build Next/TypeScript passou; após a orientação textual adicional em Notificações, seus **11 testes**, ESLint e TypeScript passaram novamente. Nenhuma dependência, rota ou artefato de build foi adicionado por esse ajuste textual.
- Ruff integral backend passou. O lint frontend usa a cópia isolada no D: com fontes iguais e dependências reutilizadas; os arquivos próprios não exigiram reinstalação no C:.
- Checkpoint consolidado: **45 contratos rápidos de CI passaram**, lint integral frontend sem erros e com 33 avisos preexistentes, Ruff integral e dos Python alterados passaram; OpenSpec estrito integral **220 itens válidos**. Os logs regeneráveis ficam fora do Git em `C:/codex-data/temp/pyp-backup-ui-preview-20261204/reminder-{local-checks,openspec-all,ruff}.log`.
- Repetição final após a proteção de cache: **17 testes backend e 4 da ação frontend passaram**, TypeScript e ESLint passaram (`reminder-final-{backend,frontend}.log`). As duas cópias frontend foram comparadas com **306 fontes iguais** cada; as exceções documentadas são o layout raiz com faixa exclusiva da fixture e `next-env.d.ts` gerado. A allowlist contém os **201 caminhos exatos** da candidata desde B1; os três arquivos de fechamento B1 locais mantêm os hashes iniciais e ficam fora do commit.

## Conferência em fixtures

Prévia em `http://127.0.0.1:3148/admin/notifications#open_selection_reminder` e `http://127.0.0.1:3148/admin/payments`: Mais filtros → Situação financeira → Seleções em aberto → Aplicar filtros → Enviar lembrete. Índice em `http://127.0.0.1:3147/`.

A fixture retorna somente o novo evento para a conferência dirigida, um cliente e três fotos sintéticas. Seus canais começam habilitados para demonstração, diferentemente dos defaults false do código real, e isso está identificado no índice. Salvar alterou a memória da fixture; a confirmação exibiu o texto personalizado com três fotos, push e WhatsApp. Em 390 × 844, sem overflow horizontal, os botões continuaram acessíveis. Confirmar e consultar o estado exibiu Na fila nos dois canais, sem simular aceite de provedor. Captura local `reminder-confirmation-desktop.jpg`, fora do Git. O harness, suas sessões e estados não executam banco, fila ou envio real.

## Servidor — leitura autorizada

Conferência SSH em 05/12: checkout de suporte 492c141c; as imagens efetivamente executadas de API, web e worker possuem label de revisão **dc3806c2**. Os containers consultados estavam saudáveis, com Nginx local em 127.0.0.1:8080. Somente metadados foram emitidos; nenhuma credencial/configuração, serviço, dado de cliente ou fila foi alterado. O checkout do host não foi usado como prova da versão executada.

## Limites e continuidade

Não houve deploy, envio para cliente real, ativação de flags, conexão de canal, alteração de credenciais ou operação de fotos. O aceite local do adapter Mock não é prova operacional de push/WhatsApp. Os canais reais dependem dos gates/configuração/sessão e do caminho de publicação já documentado. A frase sobre remoção é editável e não dispara exclusão, prazo ou scheduler. Nenhum contador de abandono ou envio em massa foi introduzido.

A candidata continua na PR draft #508 e exige CI do novo SHA antes de integração. A publicação 0134, 3.7c, arquivo frio real e carteira do proprietário conservam gates independentes; os três arquivos locais de fechamento B1 permanecem preservados. Não sincronizar specs principais nem arquivar automaticamente antes da revisão humana.
