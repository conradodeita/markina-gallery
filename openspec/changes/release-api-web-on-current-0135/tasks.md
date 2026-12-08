## 1. Perfil protegido

- [x] 1.1 Implementar e validar localmente o perfil de publicação e recuperação no schema 0135, incluindo regressão do modo histórico.
- [ ] 1.2 Após revisão, CI e autorização de produção, provar o inventário e publicar o par aprovado.

Validação local: 23 testes em Linux ARM64 emulado, incluindo publicação sem backup nem migração, sequência histórica e inventário dos dois schemas. Ruff, YAML, sintaxe Bash e OpenSpec estrito passaram.
