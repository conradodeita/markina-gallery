## 1. Implementação e validação

- [x] 1.1 Ativar hostname na escolha e ajustar a interface, preservando reservas antigas e gates.
- [x] 1.2 Enfileirar aviso no primeiro login e validar destinatário no worker.
- [x] 1.3 Validar comportamento e regressões relevantes localmente.
- [ ] 1.4 Validar recepção e wildcard em ensaio protegido antes da publicação.

Validação local: 57 testes de cadastro e hostname passaram, seis cenários que exigem PostgreSQL foram reservados para a CI, três verificações focadas passaram (reserva histórica e login com e sem TOTP), 36 testes de frontend passaram, Ruff, ESLint, build Next.js com TypeScript e OpenSpec estrito passaram. O recebimento real no canal do proprietário e o ingresso wildcard continuam pendentes de ensaio protegido.
