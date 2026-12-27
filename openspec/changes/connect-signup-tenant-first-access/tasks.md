## 1. Primeiro acesso e dados da conta

- [ ] 1.1 Vincular a sessão do portal à leitura e à reserva do endereço da conta existente.
- [ ] 1.2 Renderizar escolha, espera de liberação e entrada no subdomínio no portal.
- [ ] 1.3 Verificar isolamento, retomada da inscrição concluída e comportamento da sessão por host.

## 2. Aceite protegido

- [ ] 2.1 Integrar e publicar a correção após validação.
- [ ] 2.2 Reutilizar a conta de teste, reservar o endereço e completar a liberação pelo Console.
- [ ] 2.3 Confirmar o primeiro login no subdomínio, com o cadastro público aberto e as evidências preservadas.

A leitura diagnóstica da topologia publicada confirmou as imagens, os modelos privados e os hashes dos arquivos de ingresso. O fingerprint de diagnóstico foi 3f3da8b39607904d5bed2d2759cc0545770db8c820eefb3470e03e894485e108. Portal, Markina e configuração do cadastro retornaram HTTP 200. A leitura não criou contêineres nem alterou rotas.

A preparação protegida foi ligada à revisão da main, à aprovação do ambiente e ao fingerprint. O executor cria aliases privados para API, web e proxy e verifica as rotas privadas e públicas com cadastro aberto. O workflow de preparação ainda precisa de execução no Oracle. A promoção de portal, Markina e wildcard continua pendente.
