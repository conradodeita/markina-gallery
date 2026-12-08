## 1. Carteira durante o envio

- [x] 1.1 Remover confirmações individuais de consumo e verificar que saldo, reservas e detalhes de pendências ou falhas continuam disponíveis nos fluxos de envio cobertos.

Evidência local: o teste com 100 consumos confirmados falhou na revisão de produção com 102 linhas. Após a correção, passaram os 79 testes em três arquivos de créditos e fluxos de galeria, incluindo a atualização do saldo e a finalização de reservas.

## 2. Prazo da pasta

- [x] 2.1 Corrigir a largura do controle de dias e validar o posicionamento em cartão estreito no Chromium e o funcionamento do formulário.

Evidência local: em Chromium a 100%, a versão publicada deixava o controle ultrapassar o grupo em 42,3 px no cartão de 260 px. Após o ajuste, campo, unidade e botão ficaram contidos em cartões de 240, 260, 270, 285 e 320 px, incluindo a renovação e ambas as ordens das folhas de estilo. Passaram 14 testes de prazo e cartão de galeria.

## 3. Verificação

- [x] 3.1 Validar o OpenSpec, a análise estática, os testes relacionados e o build da interface.

Evidência local: 93 testes nos cinco arquivos afetados ou diretamente relacionados; lint com zero erros e sete avisos preexistentes em `gallery-editor.test.tsx`; TypeScript sem erros; build de produção Next.js completo; OpenSpec estrito e revisão do diff. O trabalho está em uma worktree local e requer revisão humana antes de integração e publicação.
