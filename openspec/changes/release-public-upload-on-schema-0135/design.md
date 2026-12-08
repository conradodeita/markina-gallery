## Context

O inventário, a fila e a configuração efetiva privada foram verificados. A resolução isolada do modelo do indexador produziu o hash `6fae5f99582696be7bd777cee9385bb925d6426a19ca35d447e3c0d4fef50e14`. Ver `../start-public-photo-uploads-progressively/publication-preflight.md`.

## Decisions

- Usar cópia mínima dos três módulos corrigidos sobre a imagem exata do indexador inventariado, condicionada aos hashes das fontes originais. Validar camadas e pesos antes do corte.
- Reusar o build ARM64 da API/web e a disciplina de inventário, lock, aprovação e journal dos perfis existentes, com validação explícita do schema corrente.
- Atualizar o indexador primeiro. Reter containers e imagens anteriores. Se já houver admissão MPO, a recuperação do indexador anterior só pode ocorrer depois de preservar ou concluir a carga já admitida.
