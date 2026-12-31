# Tasks

## 1. Preparação e aprovação

- [x] 1.1 Implementar preparação offline e validar localmente manifesto, Nginx e SQL da migration 0139.
- [x] 1.2 Implementar aprovação protegida com verificação da proveniência, integridade e CI e testar os contratos localmente.

## 2. Handoff operacional

- [x] 2.1 Registrar dependências do inventário e a sequência de promoção, com indicação do ponto que requer autorização operacional.
- [ ] 2.2 Validar a preparação no runner ARM64 em revisão de PR e, após integração autorizada, validar a origem do pacote e o recibo protegido na main. O operador remoto requer change própria e inventário autorizado.
