## 1. Transição interna

- [x] 1.1 Implementar e validar migração, leitura posterior e reversão dos dois bindings.
- [ ] 1.2 Integrar ao publicador protegido, provar a composição com a troca pública e revisar o plano antes da autorização operacional.

Sete testes direcionados verificaram escopo, preservação de configuração, leitura após escrita, reversão em ordem inversa e proteção contra deriva externa. A integração ao supervisor continua aberta.

## 2. Proxy operacional

- [x] 2.1 Construir o bundle versionado e validar o escopo exato das alterações.
- [x] 2.2 Ensaiar a troca e a reversão com dois proxies e a fronteira de ingresso sintética.

O bundle foi gerado a partir dos três arquivos revisados. O ensaio com dois proxies e um edge sintético confirmou Markina, wildcard autorizado, recusa de hostname inválido, bloqueio das rotas privadas e reversão. Uma requisição em andamento terminou no proxy original e o host de controle permaneceu estável. A integração dos efeitos reais ao publicador segue aberta na task 1.2.
