# Relatório de prontidão do hostname sintético

O tenant ab25556d-3ab1-4c76-ab7a-d276c758df2a tem o hostname wildcard-acceptance-20261223.pickyourpic.com.br no estado reserved. Em produção, o TLS foi aceito e o ingresso recusou o acesso HTTP com 403. Hosts desconhecidos também retornaram 403. O portal e markina responderam HTTP 200, e o cadastro público permaneceu fechado.

A imagem ARM64 da API em produção, sha256:3c5de3036b08be654e6a37a3077ed6b6f267b8191cee2c7a58d665717e87625f, passou pelo ensaio prévio com o proxy e a web em rede interna. No Oracle, novos testes em containers sem rede e com dados sintéticos confirmaram cinco casos de OTP, cookies e links canônicos entre dois tenants e dois casos de promoção com evidência, isolamento e reautenticação. Dois testes de entrega e compras adicionais passaram depois de inicializar o tenant da fixture antes do vínculo administrativo. Sem essa inicialização, a fixture falhou por chave estrangeira tanto na imagem anterior quanto na atual, antes da lógica de entrega. Nenhum serviço de comunicação externo foi acionado.

A eventual promoção deve ocorrer pelo Console do Proprietário, com reautenticação e o SHA-256 deste relatório. O aceite positivo do hostname público e o registro de auditoria dependem da promoção individual aprovada. O cadastro público deve ficar fechado e a conta e o laboratório devem ser preservados para a validação.
