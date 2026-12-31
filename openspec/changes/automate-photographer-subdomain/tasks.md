## 1. Implementação e validação

- [x] 1.1 Ativar hostname na escolha e ajustar a interface, preservando reservas antigas e gates.
- [x] 1.2 Enfileirar aviso no primeiro login e validar destinatário no worker.
- [x] 1.3 Validar comportamento e regressões relevantes localmente.
- [x] 1.4 Validar recepção e wildcard em ensaio protegido antes da publicação.

Validação local: 57 testes de cadastro e hostname passaram, seis cenários que exigem PostgreSQL foram reservados para a CI, três verificações focadas passaram (reserva histórica e login com e sem TOTP), 36 testes de frontend passaram, Ruff, ESLint, build Next.js com TypeScript e OpenSpec estrito passaram. O ensaio privado no Oracle confirmou HTTPS com certificado wildcard válido, dois logins e uma única entrega confirmada pelo proprietário.

- [x] 1.5 Emitir recibo e fingerprint a partir de um novo inventário das três imagens e dos serviços ativos.

O executor somente leitura emitiu o fingerprint 775036924b94fdecfaea56675198b93d9722b83667662459d5f8220ebd3c57b0 após duas leituras coincidentes no Oracle. A integração ao publicador permanece pendente.


- [x] 1.6 Workflow protegido em execução 52525241513, com o fingerprint confirmado.

- [x] 1.7 Preparação protegida verificada na execução 52534555212.
- [x] 1.8 Validar o recibo consumido pelo publicador e recusar divergências.

Prova local com o log do GitHub aceitou o recibo único e recusou fingerprint divergente, duplicação e digest adulterado. A validação no ambiente protegido continua pendente.

- [x] 1.9 Validar troca e reversão com digests distintos, preservando o comportamento anterior.
- [ ] 1.10 Integrar a troca do worker e o roteamento ao publicador protegido e validar a reversão conjunta.

A sequência conjunta passou em nove testes Linux ARM64. Falta conectar a sequência ao executor específico do candidato e validar os serviços preparados.

O adaptador do candidato passou em 11 testes ARM64 com simulação das fronteiras Docker e proxy. Pendente: conectar a entrada protegida à preparação da API, frontend e proxy e prover a verificação pós-troca.

A preparação reutiliza a sequência existente com parâmetros exclusivos do candidato. Treze testes ARM64 passaram. O bootstrap e a entrada GitHub protegida ainda precisam ser conectados antes de executar no Oracle.

O adaptador monta o plano do NPM antes da troca. Quatorze testes ARM64 passaram com fronteiras simuladas. A entrada de publicação protegida ainda não chama o adaptador.

- [x] 1.11 Melhorar a escolha do link no portal e verificar prévia, aviso e ativação.

A etapa do portal exibe a prévia e o aviso antes da ativação. Quatro testes do portal, ESLint direcionado e build Next.js com TypeScript passaram.

- [x] Validar o bloqueio de novos uploads antes da ativação do endereço.

Dois testes direcionados passaram, incluindo recusa HTTP 409 sem endereço, compra disponível e liberação do upload após ativação.

- [ ] Publicar o bloqueio de uploads pelo executor protegido, com fingerprint, rollback e sondas do Portal, Markina e wildcard.
- [ ] Validar em produção a conta ativa após criar a senha e o bloqueio de novos uploads antes de ativar o endereço, verificando a liberação quando os demais requisitos forem atendidos.
