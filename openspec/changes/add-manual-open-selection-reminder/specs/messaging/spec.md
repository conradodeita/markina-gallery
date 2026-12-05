## ADDED Requirements

### Requirement: Configuração do lembrete individual
O Tenant SHALL configurar o evento Lembrete de seleção em aberto com push e WhatsApp independentes, inicialmente desativados, e variáveis `{{numero_fotos}}` e `{{url_carrinho}}`. Configuração de outro Tenant MUST NOT afetar sua mensagem. O texto de remoção SHALL ser editável e MUST NOT agendar exclusão.

#### Scenario: Configurar evento
- **WHEN** o Tenant salva mensagens e canais permitidos
- **THEN** a configuração vale somente para futuras intenções da sua conta, respeitando os gates de canal existentes

### Requirement: Confirmação individual autorizada
O card da seleção em aberto SHALL permitir preparar lembrete somente para seu cliente/galeria. A confirmação SHALL mostrar destinatário, quantidade atual e mensagem/canais disponíveis. API SHALL revalidar autorização, seleção, configuração e origem e recusar snapshot divergente ou finalizado antes de persistir o evento. MUST NOT enviar em massa ou por scheduler.

#### Scenario: Seleção mudou
- **WHEN** a seleção ou configuração muda entre prévia e confirmação
- **THEN** o envio é recusado e requer nova conferência

#### Scenario: Outro Tenant
- **WHEN** o fotógrafo tenta usar cliente ou galeria de outra conta
- **THEN** nenhuma prévia privada, mensagem ou entrega é produzida

### Requirement: Link de carrinho e quantidade confiáveis
As respostas de prévia e recibo SHALL usar `Cache-Control: private, no-store` para não reutilizar dados privados ou desatualizados no navegador.

As variáveis SHALL derivar da seleção atual autorizada do cliente e de URL HTTPS no host canônico do Tenant, sem token de autenticação. O carrinho SHALL continuar exigindo a sessão própria do cliente. URLs externas, campos arbitrários ou corpo adulterado no POST MUST NOT definir a mensagem enviada.

#### Scenario: Cliente abre lembrete
- **WHEN** acessa o link ou toca o push
- **THEN** entra no carrinho pelo fluxo autenticado existente, sem acesso à seleção de outra pessoa

### Requirement: Entrega idempotente e verificável
Confirmação SHALL registrar evento/entregas na transação e auditoria, sem enviar no HTTP. Repetição da mesma intenção MUST NOT duplicar entregas. O worker SHALL cancelar seleção finalizada, alterada ou não autorizada antes do transporte. UI SHALL distinguir fila, aceite, falha, ausência de canal e resultado incerto; ausência de inscrição push MUST NOT ser tratada como entrega.

#### Scenario: Duplo clique ou resposta perdida
- **WHEN** a mesma intenção é confirmada novamente
- **THEN** o mesmo recibo é retornado sem nova entrega

#### Scenario: Finalização enquanto aguarda
- **WHEN** o cliente finaliza ou perde acesso antes do processamento
- **THEN** o worker cancela o lembrete sem chamar o provedor
