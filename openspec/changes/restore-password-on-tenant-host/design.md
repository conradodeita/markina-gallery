## Context

A interface já usa uma rota relativa. O controle de recuperação reconhece as origens centrais e a geração reutiliza a origem pública global. A especificação de autenticação mantém o segundo fator quando ativo e a resposta neutra.

## Decisions

- Reusar o resolver de ingresso wildcard e restringir o pedido ao tenant ativo de endereço pronto, com origem HTTPS exata. A conta SHALL possuir e-mail verificado e seu único vínculo administrativo ativo SHALL pertencer ao tenant. O fluxo no subdomínio inclui contas anteriores ao cadastro público.
- Nos domínios centrais autorizados, o comportamento legado SHALL continuar disponível. Se uma conta do website já possuir subdomínio pronto, o link gerado SHALL apontar para lá. Uma origem central que também seja o endereço canônico liberado SHALL atender os administradores do próprio tenant.
- Reusar o destino cifrado do token para vincular a redefinição ao UUID do tenant e ao hostname. A API SHALL conferir origem e vínculo ativo do token antes de consumi-lo. Links legados sem destino cifrado seguem o contrato em vigor.
- A recuperação SHALL conservar os controles de envio existentes e independer do interruptor de novos cadastros. A mudança usa as rotas atuais e dispensa migração.

- O portal em /photographer-signup SHALL oferecer um modal de entrada com navegação ao subdomínio informado e a opção Esqueci minha senha. O modal SHALL receber só o e-mail na recuperação. A origem pública de cadastro autorizada SHALL encaminhar pedidos de contas verificadas, sejam antigas ou futuras, para o endereço canônico pronto e reconhecido pelo ingresso.
- Usar as rotas já encaminhadas no portal e manter a confirmação neutra. As opções de recuperação nos subdomínios permanecem disponíveis. Para contas sem endereço liberado, o fluxo legado segue as regras de elegibilidade anteriores.

- A preparação protegida SHALL conferir a CI do produto, as imagens ARM64, a topologia ativa e o fingerprint. O proxy candidato SHALL usar aliases privados e validar cadastro e recuperação nas origens do portal e do tenant. A preparação SHALL preservar as rotas públicas e os recibos anteriores.

- A preparação conjunta SHALL vincular a API 57ce3d3e e o frontend ad5b4aea aos digests importados e às respectivas CIs. Os aliases da preparação anterior SHALL permanecer disponíveis. O novo frontend inclui o convite corrigido no PR #579.

- A orientação de recuperação SHALL usar linguagem do fotógrafo, identificando o site do estúdio e o e-mail da conta sem exigir conhecimento de termos internos da plataforma.
