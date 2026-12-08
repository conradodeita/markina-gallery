## 1. Recuperação do consumidor

- [x] 1.1 Implementar o build ARM64 e o canal protegido de troca exclusiva do worker com cenários sintéticos de publicação e recuperação.
- [ ] 1.2 Integrar após CI e revisão, validar o artefato e, com as autorizações de produção, importar e inventariar.
- [ ] 1.3 Publicar com aprovação do fingerprint e comprovar o worker dedicado saudável, HTTPS e o estado dos demais serviços.

Validação da implementação: 56 testes em Linux ARM64 emulado, incluindo arquivo Docker, vínculo do pedido, bootstrap com módulos fixados, troca graciosa e recuperação. Ruff, OpenSpec estrito e sintaxe YAML/Bash passaram. O build nativo da revisão aprovada pertence à tarefa 1.2.
