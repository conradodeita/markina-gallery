# Tasks

## 1. Preparação protegida

- [ ] 1.1 Provar em PostgreSQL descartável a compatibilidade com os binários anteriores e a atomicidade da expansão sob contenção.
- [ ] 1.2 Implementar e testar a recusa de SHA, schema, manifesto, backup ou autorização divergentes e a troca/recuperação limitada a API e web.
  - [x] Validar o carregamento de módulos fixados com Python sem dependências de aplicação e a leitura do pacote Alembic pelo verificador da imagem candidata.
- [ ] 1.3 Validar a CI e documentar inventário atualizado, portas e subdomínio, plano de impacto e recuperação antes de solicitar autorização operacional.

## Workflow follow-up

- O proprietário aprovou a implementação do canal dedicado. A execução em produção exige aprovação específica e o gate do ambiente protegido.
