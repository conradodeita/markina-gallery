## Context

Os fluxos administrativos de envio usam o mesmo painel de saldo. O estado confirmado da operação alimenta a carteira e a reconciliação; sua apresentação individual repete informação em lotes longos. O componente de prazo tem uma largura compacta de 5,25 rem, mas um seletor genérico de formulário pode estender o campo até a largura inteira e empurrar a unidade para fora do controle.

## Decisions

- Renderizar linhas somente para estados que requerem informação por arquivo. O consumo confirmado continua no estado retornado pelo servidor e se reflete no saldo e no total de fotos enviadas.
- Dar precedência à largura do campo dentro do componente de prazo e permitir que campo, unidade e rótulo se acomodem em uma coluna de largura limitada. O limite do cartão determina o tamanho disponível.
