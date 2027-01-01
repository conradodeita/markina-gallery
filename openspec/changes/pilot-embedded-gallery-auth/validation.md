# Validation

## Escopo local

Implementação isolada em `codex/pilot-embedded-gallery-auth`, a partir do snapshot de `origin/main` em `07c4aa85`. O checkout original continua com o seu trabalho preexistente. Nenhuma ativação operacional foi executada.

## Evidências

- Configuração e login testados com dados sintéticos. A suíte local de autenticação legada e incorporação passou com 31 testes. Após o reforço de consumo concorrente, 11 testes focados passaram, cobrindo conclusão única, configuração, sessão da mesma conta ou de outra conta, proteção do painel, política de sessão separada do app, expiração e bloqueio da entrega pendente após desativação. Ruff passou em backend/app, backend/tests e na migração.
- Editor, entrada direta e rota incorporável passaram em 111 testes do Vitest em conjunto. A edição final do formulário também passou nos 4 testes focados da rota e interface do modal.
- Lint e build do frontend passaram. O lint amplo reportou 32 avisos nas superfícies existentes e nenhum erro. O typecheck também passou.
- Smoke HTTP local do Next compilado com API sintética confirmou o encaminhamento do Host do tenant, CSP com origem exata, cabeçalho sem cache e bloqueio de contexto inválido. A validação estática do Nginx passou em contêiner descartável.
- Em PostgreSQL 17.11 descartável, a revisão `20261230_0139` foi aplicada sobre `20261213_0138` com uma galeria sintética preexistente. A galeria foi preservada com a configuração vazia, e o índice único e a nova coluna de desafio foram confirmados.
- Piloto em loopback com site HTTPS em origem separada, galeria Padrão sintética e OTP local fixo, sem entrega externa. Chromium desktop com perfil Pixel 7 e WebKit desktop com perfil iPhone 13 chegaram à galeria após a abertura automática e validaram o link direto com o iframe bloqueado. WebKit também concluiu pelo botão após suprimir a tentativa automática. Os controles foram acionados pelo teclado no roteiro. O toque sintético no Chromium não disparou a solicitação de OTP nas tentativas realizadas e segue inconclusivo. Conforme a orientação do proprietário, a confirmação em aparelhos físicos fica para a validação em produção autorizada.

## Pendências

- Repetição do toque no Chromium desktop 160 com perfil Pixel 7. No DPR padrão de 2,625, o iframe de 364 px foi reportado internamente com 139 px em uma execução e os eventos atingiram o fundo do documento ou o campo de telefone, sem submeter o formulário. Mantido o perfil com toque e alterado apenas o DPR para 1, o iframe reportou 364 px, o botão recebeu o toque e o formulário foi submetido. Passaram o pedido de OTP por toque, a abertura automática, o toque no botão de continuação com a tentativa automática suprimida e o link direto. O resultado confirma os cenários na emulação ajustada. A validação física continua pendente.

- A tarefa 1.3 é parcial. O editor oferece aviso preventivo na configuração de incorporação e ação persistente para copiar o novo trecho após troca. A troca efetiva de link permanece no procedimento excepcional de incidente do backend, conforme `consolidate-shared-private-galleries-and-progressive-sales`. Uma tela de confirmação de troca no painel depende de alinhamento explícito com essa decisão. Não foi criado um novo controle de rotação.
- As tarefas 3.2 e 3.3 dependem da escolha de conta, galeria Padrão com link reconstruível e origem exata do site, além de autorização operacional e de publicação. Validar em Safari iOS e Chrome Android a navegação após o OTP, a recuperação por botão, a troca de conta e a sessão do app instalado no retorno. Ensaiar a republicação apenas no contexto autorizado.
