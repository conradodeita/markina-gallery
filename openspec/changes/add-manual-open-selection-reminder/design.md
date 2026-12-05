# Design

## Decisions
Reutilizar NotificationSetting/Event/Delivery e transporte existente. Novo evento open_selection_reminder, inicialmente desativado nos dois canais, configurável pelo Tenant. URL HTTPS gerada no servidor pelo host canônico, caminho /library/cart, sem token de login ou identificação do cliente no URL. Push admite URL no texto e abre o mesmo caminho autenticado. Não confiar em Host ou URL fornecida pelo navegador.

Ação vinculada ao par cliente/galeria do card. Conferir acesso e selecionar somente fotos atuais autorizadas, ainda não congeladas em pedido; ausência, finalização, acesso revogado, mídia indisponível ou divergência da contagem impede envio. Lock do cliente na confirmação segue a serialização de seleção/checkout. Fingerprint inclui seleções, configuração efetiva, canais e origem canônica; mudança após confirmação exige nova revisão. Worker revalida seleção/origem e não envia snapshots desatualizados.

Preview retorna intenção UUID gerada no servidor. Confirmar conserva UUID nos retries e event_key único inclui Tenant/cliente/galeria, snapshot e intenção; repetição não cria eventos novos. Nova intenção explícita permite novo lembrete. Guardar estado por canal nas filas existentes e mostrar recibo sem confundir agendamento com entrega. Timeout de confirmação conserva a intenção para consulta/retry idempotente. Nenhum retry cego de WhatsApp incerto.

Gates e inscrição push/sessão válida, telefone verificado e canal WhatsApp do próprio Tenant continuam obrigatórios. Sem canal utilizável, orientar configuração em vez de alegar envio. A configuração e os textos vistos na confirmação devem coincidir com o evento persistido. Auditoria não contém mensagem/telefone/segredos.

## Risks
Corrida com finalização: lock/revalidação no servidor e revalidação antes de transporte; sem promessa de atomicidade entre banco e provedor externo. Link exige sessão do destinatário, sem conceder acesso ao carrinho de outra pessoa. Preservar critérios e finanças dos pedidos existentes.
