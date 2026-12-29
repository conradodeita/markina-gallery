## 1. Implementação e validação

- [x] 1.1 Ativar hostname na escolha e ajustar a interface, preservando reservas antigas e gates.
- [x] 1.2 Enfileirar aviso no primeiro login e validar destinatário no worker.
- [x] 1.3 Validar comportamento e regressões relevantes localmente.
- [x] 1.4 Validar recepção e wildcard em ensaio protegido antes da publicação.

Validação local: 57 testes de cadastro e hostname passaram, seis cenários que exigem PostgreSQL foram reservados para a CI, três verificações focadas passaram (reserva histórica e login com e sem TOTP), 36 testes de frontend passaram, Ruff, ESLint, build Next.js com TypeScript e OpenSpec estrito passaram. O ensaio privado no Oracle confirmou HTTPS com certificado wildcard válido, dois logins e uma única entrega confirmada pelo proprietário.

- [x] 1.5 Emitir recibo e fingerprint a partir de um novo inventário das três imagens e dos serviços ativos.

O executor somente leitura emitiu o fingerprint 775036924b94fdecfaea56675198b93d9722b83667662459d5f8220ebd3c57b0 após duas leituras coincidentes no Oracle. A integração ao publicador permanece pendente.

- [ ] 1.6 Validar o inventário via workflow protegido na main após revisão humana.
