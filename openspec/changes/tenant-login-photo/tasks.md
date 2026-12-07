## 1. Implementação e validação

- [x] 1.1 Implementar e validar o comportamento com dados sintéticos. Edge a 100%, nas dimensões 1366 × 768, 1024 × 650 e 768 × 1024, confirmou foto e entrada inicial sem rolagem, incluindo o formulário de fotógrafo. Em 390 × 844 a foto não foi requisitada. Testes do frontend cobrem atualização da prévia após upload. PostgreSQL sintético confirmou isolamento A/B e ciclo de migração em banco descartável. Preservação simulada de ativos e linters aprovados.
- [ ] 1.2 Publicação coordenada após revisão. A adição 20261207_0135 exige aplicação de schema e troca de API/web autorizadas em janela própria.
