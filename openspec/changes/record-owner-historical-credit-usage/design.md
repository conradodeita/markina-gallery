# Design

## Context

A versão publicada entende carteiras finitas e suporta concessão auditada. A carteira própria em produção depende da conversão protegida registrada em `use-finite-owner-credits`. O acervo anterior deve ter visibilidade histórica, com saldo de abertura zero.

## Goals / Non-Goals

**Goals**

- Exibir o consumo equivalente anterior ao marco de corte como informação na tela de Créditos.
- Confirmar o saldo de abertura zero e validar a fronteira de autorização da concessão manual.

**Non-Goals**

- Cobrança retroativa, saldo promocional automático e mudanças nas modalidades de compra dos fotógrafos.

## Decisions

1. Persistir uma apuração agregada vinculada à identidade do tenant próprio e à conversão, consultável no contexto do extrato. Mantê-la fora do cálculo financeiro evita efeitos em saldo, reservas, revogação e conciliação. A reexecução usa a mesma identidade de conversão e o mesmo corte.
2. Contar uma vez cada cadastro ainda existente de JPEG de conteúdo do tenant próprio no corte, usando o estado publicado ou o evento de importação gravado após armazenamento como evidência de envio. Um cadastro sem essas evidências fica em uma contagem de cobertura separada. Excluir capas, mídias auxiliares e fotos já excluídas. O reenvio do mesmo cadastro não soma, e arquivos idênticos registrados como fotos distintas contam individualmente, conforme o contrato de crédito por foto. Usar a taxa informativa atual de um crédito por foto, sem presumir preços históricos. Esta regra deriva de register_folder_photo_asset, upload_photo_source e reserve_photo_credit. O preflight em produção deve revisar a cobertura antes de publicar a apuração.
3. Reutilizar o comando protegido de conversão e a concessão existente. Conferir saldo zero dentro da transação e distinguir o saldo inicial de concessões posteriores. Apresentar `0,00` para a abertura própria, mantendo quantidades inteiras na contabilidade.
4. Garantir a permissão nas rotas de API, com validação explícita de `PlatformOwner` independente da visibilidade do formulário.

## Risks / Trade-offs

- Histórico parcial pode distorcer o equivalente. Ensaiar a classificação, explicitar a cobertura e interromper a abertura informativa quando a origem for inconclusiva.
- Uploads concorrentes podem atravessar o corte. Usar as guardas operacionais e transacionais de conversão e revalidar o corte antes de publicar o resumo.
- Saldo legado inesperado impede a abertura zero. Inventariar e reconciliar o estado antes de qualquer aplicação.

## Publicação separada da conversão

A origem 0134 publicada fornece identidade dos dez serviços pelo journal protegido. O novo programa liga a esse recibo a revisão integrada e apenas os modelos de API e web. Reutiliza empacotamento ARM64, seleção por identidade, projeção Compose, trava e registro de fases. O estado inicial e o final exigem schema 0134. A recuperação preserva as imagens e containers retidos na operação e exige nova autorização. Os oito serviços fora do alvo continuam vinculados à mesma configuração e identidade.

A apuração informativa e a conversão ficam em transação posteriormente autorizada, com inventário renovado e o candidato publicado confirmado. A primeira concessão segue o Console de Créditos, acionada pelo proprietário depois da conversão.
