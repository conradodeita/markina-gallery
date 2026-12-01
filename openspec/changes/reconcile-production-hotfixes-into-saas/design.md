## Context
Base39c32662. Fontes fix-production-upload-worker-and-owner-feedback em e93c1bb4/basebfe511f8 e fix-production-sales-financial-filters em6a4907a1/paie93c1bb4. O código API local dessas fontes não contém todos os deltas de runtime: patchers descrevem quatro gates no_key_update e ordem galeria→pasta em duas transações. Portar semanticamente, nunca executar patchers com hashes de baseline antiga.
## Decisions
- Manter gate da conta e barreiras Tenant, arquivo/encerramento; usar NO KEY UPDATE apenas nos pontos aprovados, preservando defaults dos demais consumidores.
- Ler parent_id com Tenant, bloquear galeria antes da pasta e revalidar relação. Após commit receiving, readquirir galeria elegível antes de pasta/write_source. Antecipar lock de conta antes do primeiro require_media_photo no gerador; rollback da transação inválida antes de registrar falha.
- confirmedUploads só cresce após uploadJpeg resolver. Erro de cadastro/envio não interrompe os demais; fechamento pendente é distinto de envio incompleto; preservar carteira finita e mensagens de erro.
- financial_status=open_selections é filtro de leitura; payment_method opcional pix/credit_card, mesmo contrato na listagem/CSV, sem alterar estado financeiro.
- Worker restart unless-stopped deve entrar no Compose de desenvolvimento, sem aplicar isso ao servidor. Preservar target backup-worker e shutdown gracioso do ajuste já integrado.
## Risks / Trade-offs
Não declarar erradicação de deadlocks nem conclusão dos lotes em produção. Preservar foto receiving e pendências históricas. Resultados das fontes só são reutilizados quando não mudaram premissas; porte exige testes afetados na nova base.
## Migration Plan
Sem migrations/deploy. PR com CI/SHA exato, revisão e autorização de merge próprias. Reconciliar fila documental depois da integração, sem arquivar changes operacionais sem revisão humana.

## Precedência da carteira finita do proprietário
A decisão use-finite-owner-credits permanece obrigatória: proprietário opera como Tenant com carteira finita e concessão própria auditada. O porte deste hotfix não autoriza criar/restabelecer carteira ilimitada por papel PlatformOwner. O filtro visual de itens unmetered só deduplica respostas legadas do servidor; saldo/reserva/consumo finite devem permanecer visíveis e autoritativos.
A main39c32662 ainda não integra a implementação da frente use-finite-owner-credits preservada em D:/pyp-owner-finite-credits; não declarar essa política implementada pelo presente porte. O candidato de publicação precisa incluir essa frente e sua validação antes de satisfazer o requisito comercial, sem converter a carteira real ou debitar histórico nesta etapa. Uma regressão já existente nessa frente foi reaproveitada para provar que o proprietário em carteira finite concede a si, reserva/consome, esgota saldo e mantém administração de outras contas após o porte.

## Prova da serialização com suspensão
O lock antecipado da conta serializa a geração autorizada e a suspensão: suspensão confirmada antes da admissão recusa geração; geração que já detém o lock termina sua transação antes de a suspensão concorrente poder confirmar. Após suspensão confirmada, novas gerações são recusadas. Preservar a revalidação existente antes de publicar, sem remover o lock para satisfazer fixtures que esperavam uma suspensão síncrona dentro do callback de render. A prova PostgreSQL deve limitar a espera da transação concorrente e conferir o conflito real de lock, além de A suspensa/B progredindo; não elevar timeouts nem desativar a cobertura.
