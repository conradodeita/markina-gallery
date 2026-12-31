# Design

## Context

O link atual resolve a galeria e seu contexto de acesso. O backend aplica as regras do modo Padrão e o OTP de cliente por WhatsApp. Uma página externa que incorpora o modal opera em outro contexto de navegação e pode ter cookies de terceiros bloqueados.

## Goals / Non-Goals

- Reutilizar a interface e o serviço de OTP do fluxo contextual, com autorização sempre no servidor.
- Concluir a sessão na navegação principal do Pick-your-Pic, sem exigir armazenamento de terceiros.
- Limitar a incorporação à entrada do cliente. Login do fotógrafo, navegação da galeria e demais áreas ficam fora do iframe.

## Decisions

1. **Configuração por galeria.** Persistir a ativação e uma origem HTTPS exata, normalizada como esquema, host e porta efetiva. Validar a permissão de gestão da galeria no servidor. Emitir um endereço de incorporação revogável que apunte para a configuração e o link elegível. A origem controla a exibição, enquanto o link, a elegibilidade e o OTP controlam o acesso. Alterar a origem ou desligar a opção invalida o contexto incorporado anterior. A rotação do link invalida o trecho anterior e permite gerar outro.
2. **Rota dedicada servida pelo Pick-your-Pic.** Aplicar CSP `frame-ancestors` com a origem exata na resposta final do modal e em suas páginas de erro aplicáveis. Manter a proteção de enquadramento das demais rotas. Conferir os cabeçalhos efetivos no proxy. Usar um botão direto independente do iframe para funcionar mesmo se ele for bloqueado. O fotógrafo publica o trecho no seu site.
3. **Transição para a página principal.** O modal informa que a galeria abrirá no Pick-your-Pic após a validação. Ao completar o campo, o modal envia o OTP e, após a validação, tenta abrir a galeria automaticamente na navegação principal. Se a transição não ocorrer, o modal oferece **Continuar para a galeria** enquanto a autorização estiver válida. Ambos os caminhos enviam a mesma autorização opaca de vida curta e uso único diretamente ao Pick-your-Pic, fora de URLs e sem entregá-la à página hospedeira. O servidor vincula a autorização à identidade verificada, ao tenant, à galeria e à configuração vigente.
4. **Sessão e troca de conta.** Verificar a sessão de cliente a partir de um pedido de mesma origem na página principal, antes de emitir ou substituir a sessão. O envio inicial a partir do iframe pode chegar sem o cookie de sessão `SameSite=Lax`. Se não houver sessão de cliente ou se ela pertencer à identidade verificada, concluir automaticamente. Se houver outra conta de cliente, pedir confirmação no próprio Pick-your-Pic. Ao cancelar, invalidar a tentativa e preservar a sessão anterior. Na conclusão, revalidar a elegibilidade e a sessão relevante para a decisão, consumir a autorização atomicamente, criar o cadastro se necessário, aplicar o vínculo e os efeitos de primeiro acesso e estabelecer a sessão. Usar destino resolvido pelo servidor e impedir duplicação por repetição ou concorrência. Tentativas abandonadas ou canceladas não produzem esses efeitos.
5. **Mesma política de acesso.** Revalidar a configuração e o contexto do link no pedido, reenvio, validação e conclusão. Reusar limites e respostas neutras do OTP para evitar caminhos paralelos de envio. Auditar alterações de configuração e autenticação conforme os controles existentes. Excluir OTP, credenciais, autorização de transição e URLs de acesso dos logs e da telemetria da incorporação.
6. **Republicação após a rotação.** No painel, antes de confirmar a substituição do link de uma galeria com incorporação habilitada, avisar que o modal e o botão publicados ficarão desatualizados. Depois da troca, manter visíveis a instrução **Atualize o trecho no seu site** e a ação **Copiar novo trecho**, inclusive ao reabrir o painel. O fotógrafo publica o novo trecho. A ação de copiar não comprova a publicação externa.

Se a autorização de transição expirar antes da conclusão, inclusive na tela de confirmação da troca, informar que o prazo acabou. Oferecer **Solicitar novo código** para reiniciar a validação conforme as regras de OTP e **Abrir galeria** para seguir pelo link direto vigente. A expiração preserva a sessão anterior e encerra a tentativa sem efeitos de cadastro, vínculo ou primeiro acesso.

Para gerar o trecho com o endereço atual, usar uma capacidade pública assinada e reconstruível na configuração do piloto. Uma capacidade legada sem endereço reconstruível continua com o acesso direto vigente e fica inelegível para ativar o modal. A configuração não substitui links publicados automaticamente.

## Risks / Trade-offs

- **Sessões preexistentes** → preservar a sessão administrativa e orientar o uso de outro perfil ou janela privativa. Reutilizar a sessão reconhecida da mesma identidade. Se a sessão do app instalado estiver em contexto separado, aplicar a política de sessão vigente e verificar o retorno ao app no piloto. Revalidar a sessão efetiva antes de confirmar qualquer substituição.

- **Site bloqueia iframe ou navegação principal** → manter o botão direto fora do frame e testar em Safari iOS e Chrome Android com as restrições a cookies de terceiros disponíveis.
- **Site incorpora via frames intermediários** → validar a política com o site real. A CSP verifica toda a cadeia de ancestrais, e o piloto autoriza uma única origem exata.
- **Revogação durante o fluxo** → revalidar no consumo e verificar repetição e concorrência. Desligar a incorporação invalida tentativas pendentes. Sessões já estabelecidas seguem a revogação e autorização normais.
- **Isolamento de contas em evolução** → limitar a ativação a uma conta operativa autorizada enquanto os gates de isolamento de tenants não estiverem validados. Usar fixtures de contas distintas para verificar o escopo das operações.

## Migration Plan

Prever configuração ausente ou desativada para todas as galerias existentes. Validar localmente com dados sintéticos antes de propor ativação em ambiente remoto. Para o piloto, obter inventário, portas/subdomínio, plano de impacto zero e autorização explícita antes de qualquer ação remota. Reverter a exposição desligando a opção e removendo o trecho do site. O link direto segue o ciclo de vida atual.
