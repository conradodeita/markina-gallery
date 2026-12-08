## 1. Correção do upload público

- [x] 1.1 Reproduzir o bloqueio de início com seleção sintética e implementar conferência e envio progressivos, com reaproveitamento do fingerprint e progresso de leitura.
- [x] 1.2 Validar uma seleção de 1.019 arquivos, confirmação e recusa de duplicatas, contabilização de falhas e compatibilidade com os lotes de pastas restritas.
- [x] 1.3 Reproduzir com MPO sintético o erro 422 da câmera e aceitar JPEG com miniaturas auxiliares na API e na alta resolução. Verificar quadro principal, prévias, rejeição de formato fora do contrato, saldo e retry idempotente.

## 2. Validação

- [x] 2.1 Revisar o diff e os consumidores alterados em busca de duplicação e código substituído. Executar testes focados, lint, typecheck, build, `openspec validate --strict` e `git diff --check`.

## Evidências locais

- O teste de 1.019 arquivos falhou na base porque nenhum envio começava enquanto o segundo ainda estava em leitura. Com o ajuste, o primeiro começou nessa condição e a simulação confirmou as 1.019 transferências. A suíte focada do editor e de upload passou 81 testes, incluindo repetições autorizadas ou ignoradas, falha individual e lotes restritos. As respostas de transporte e carteira são sintéticas.
- O arquivo MPO sintético com foto principal e miniatura Full HD gerou 422 antes da correção. Com o ajuste, passaram 7 casos da rota e carteira em PostgreSQL efêmero, incluindo MPO válido, segunda foto em vez de miniatura, primária truncada, persistência do payload, prévia da imagem principal, replay e saldo. Passaram também 5 testes de alta resolução e referência com Pillow 13.0.0, incluindo o decodificador do worker em uma foto sintética e o ciclo do armazenamento temporário.
- Build Next.js, TypeScript, ESLint direcionado (zero erros e 10 avisos preexistentes), Ruff direcionado, OpenSpec strict e diff passaram. A revisão confirmou o reuso da transferência e da mensagem de duplicatas no editor e a retirada da segunda leitura de JPEGs públicos para criar a chave. As telas restritas e o servidor continuam aplicando seus contratos existentes.

## Publicação

A integração e a publicação dependem de revisão humana, CI e autorização explícita. A validação local não mede a duração de um lote real nem demonstra a aceitação em produção. A sincronização do delta depende da revisão e publicação verificadas.
