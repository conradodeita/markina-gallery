## 1. Primeiro acesso e dados da conta

- [ ] 1.1 Vincular a sessão do portal à leitura e à reserva do endereço da conta existente.
- [ ] 1.2 Renderizar escolha, espera de liberação e entrada no subdomínio no portal.
- [ ] 1.3 Verificar isolamento, retomada da inscrição concluída e comportamento da sessão por host.

## 2. Aceite protegido

- [x] 2.1 Integrar e publicar a correção após validação.
- [x] 2.2 Reutilizar a conta de teste, reservar o endereço e completar a liberação pelo Console.
- [x] 2.3 Confirmar o primeiro login no subdomínio, com o cadastro público aberto e as evidências preservadas.

A leitura diagnóstica da topologia publicada confirmou as imagens, os modelos privados e os hashes dos arquivos de ingresso. O fingerprint de diagnóstico foi 3f3da8b39607904d5bed2d2759cc0545770db8c820eefb3470e03e894485e108. Portal, Markina e configuração do cadastro retornaram HTTP 200. A leitura não criou contêineres nem alterou rotas.

A preparação protegida foi ligada à revisão da main, à aprovação do ambiente e ao fingerprint. O executor cria aliases privados para API, web e proxy e verifica as rotas privadas e públicas com cadastro aberto. O workflow de preparação ainda precisa de execução no Oracle. A promoção de portal, Markina e wildcard continua pendente.

O run 52156786800 concluiu a preparação privada com os três candidatos saudáveis e sem portas publicadas. O portal, Markina e a configuração responderam 200, e a sonda wildcard bloqueada respondeu 403. A promoção protegida e o aceite da conta existente continuam pendentes.

A promoção foi implementada em workflow separado. As sondas privadas confirmaram o caminho registrado nos logs da API e do proxy candidatos. A validação local passou em 13 testes direcionados, incluindo falha em arquivo customizado, resposta ambígua do NPM e falha na verificação posterior à troca.

A publicação protegida 52163299121 confirmou o novo proxy para o portal, Markina e wildcard. Com a conta de teste existente, o Console liberou o endereço reservado, o botão Entrar no painel abriu o login no próprio subdomínio e a Central do Fotógrafo foi conferida visualmente após o login. O cadastro permaneceu aberto. A recuperação de senha pelo próprio endereço segue na change restore-password-on-tenant-host.
