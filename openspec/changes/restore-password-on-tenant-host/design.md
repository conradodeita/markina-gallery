## Context

A interface já usa uma rota relativa. O controle de recuperação reconhece as origens centrais e a geração reutiliza a origem pública global. A especificação de autenticação mantém o segundo fator quando ativo e a resposta neutra.

## Decisions

- Reusar o resolver de ingresso wildcard e restringir o pedido ao tenant ativo de endereço pronto, com origem HTTPS exata. A conta SHALL possuir e-mail verificado e seu único vínculo administrativo ativo SHALL pertencer ao tenant. O fluxo no subdomínio inclui contas anteriores ao cadastro público.
- Nos domínios centrais autorizados, o comportamento legado SHALL continuar disponível. Se uma conta do website já possuir subdomínio pronto, o link gerado SHALL apontar para lá. Uma origem central que também seja o endereço canônico liberado SHALL atender os administradores do próprio tenant.
- Reusar o destino cifrado do token para vincular a redefinição ao UUID do tenant e ao hostname. A API SHALL conferir origem e vínculo ativo do token antes de consumi-lo. Links legados sem destino cifrado seguem o contrato em vigor.
- A recuperação SHALL conservar os controles de envio existentes e independer do interruptor de novos cadastros. A mudança usa as rotas atuais e dispensa migração.
