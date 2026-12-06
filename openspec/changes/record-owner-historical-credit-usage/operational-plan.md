# Plano operacional da carteira do proprietário

## Escopo e autorização

Preparar a publicação do código e, em operação autorizada separada, converter somente a carteira própria do proprietário. O destino previsto é markina.pickyourpic.com.br com HTTPS 443 e o listener interno existente 127.0.0.1:8080. Confirmar esses vínculos em leitura na janela. O PostgreSQL continua na rede interna atual. A conversão não requer porta nova, troca de proxy, alteração de credencial ou migration de schema.

O caminho de produção será definido e revisado com o SHA integrado e o recibo de CI. A função de conversão é interna à aplicação e recebe transação do chamador. Não criar rota pública ou disparar o workflow de UI 0134 como substituto da operação específica de dados. Submeter o executor protegido que vincula aprovação, SHA, identidade do proprietário, fingerprint e recibo antes de qualquer execução de escrita.

## Inventário protegido em leitura

- Identificar a revisão em execução, o schema, as imagens, o listener e a saúde dos serviços vinculados. Confirmar backup global íntegro e recuperabilidade conforme o preflight da carteira.
- Verificar que existe um único vínculo ativo do proprietário com seu tenant. Confirmar modo ilimitado, saldo algébrico zero, nenhuma operação de upload, compra ou recuperação com risco de atravessar a troca e ausência de reservas pendentes. Registrar evidência de quiescência do próprio tenant.
- Apurar contagens agregadas do tenant próprio com a regra ensaiada. Registrar quantidade confirmada, quantidade sem confirmação, marco de corte e cobertura das fontes. Revisar a cobertura antes do GO e interromper a operação se ela for inconclusiva para o acervo que se pretende representar.
- Confirmar os contratos de autenticação forte e concessão exclusiva do proprietário. A evidência sanitizada omite IDs públicos de clientes, nomes de arquivos, conteúdo das mídias, credenciais e extratos pessoais.

## Conversão e verificação

1. Na janela aprovada, aplicar sob trava operacional e com novos uploads próprios em quiescência comprovada. Revalidar saldo, reservas, identidade, corte e cobertura dentro da transação autorizada. Abortar se houver divergência. Confirmar modo finito, saldo zero e resumo informativo único antes do commit.
2. Conferir a tela de Créditos em sessão do proprietário, HTTP, saúde e operação dos demais Tenants. Entregar ao proprietário com saldo 0,00 para a primeira concessão e upload de teste deliberados.
3. Reutilizar o procedimento de rollback de use-finite-owner-credits. Antes do commit, qualquer falha reverte a transação. Depois do commit, reconciliar o estado sem editar lançamentos existentes ou revertê-los automaticamente após novas operações financeiras.

Referência operacional da conversão em [conversion-preflight.md](../use-finite-owner-credits/conversion-preflight.md).
