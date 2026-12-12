# Tasks

## 1. Persistência e contratos

- [x] 1.1 Implementar migration aditiva e campos de apresentação em pacotes. Validar regras e valores legados com upgrade a partir do head anterior em PostgreSQL local descartável, leitura do pacote preexistente e gravação de textos após a migration.
- [x] 1.2 Integrar validação, serialização e gravação às rotas atuais com autorização, senha, TOTP, auditoria e idempotência. Cobrir criação, edição, limpeza, payload legado, replay anterior à mudança, colisão de chave, textos e chaves de ícone inválidos, persistência da associação texto–ícone, acesso indevido e catálogo que retorna somente os pacotes elegíveis.

## 2. Catálogo e formulário

- [x] 2.1 Adicionar benefícios com seletor de ícones nomeados e prévia, selo e rótulo de compra ao formulário atual do proprietário. Testar criar, reabrir, editar e limpar textos e ícones por pacote, incluindo reset para o ícone padrão, preservando a entrada monetária em centavos no payload e a confirmação existente.
- [x] 2.2 Aplicar os cartões translúcidos com degradê, destaque, faixa de créditos com ícone fixo, ícones dos benefícios e grade responsiva. Testar preço e quantidade de API, ícone escolhido e padrão, campos personalizados e legados, catálogo vazio, bloqueios de compra e legibilidade com textos longos. Conferir consumidores antes de substituir regras CSS da área afetada.
- [x] 2.3 Apresentar o checkout existente no diálogo temático. Com o provedor simulado, verificar o resumo autoritativo, recusa de preparação, retomada pelo histórico, PIX e cartão, estados de pagamento e foco via teclado. Confirmar que abrir o diálogo não aciona submissão financeira.

## 3. Validação integrada

- [x] 3.1 Validar as dez paletas em Claro/Escuro, contraste das superfícies, dos controles e dos ícones, redução de movimento, rolagem do diálogo e grade em celular, tablet e desktop, incluindo tela baixa e zoom de 200%. Conferir Chromium (Chrome/Edge), Firefox e WebKit (Safari), exercitar o degradê com desfoque desativado e registrar os motores e dispositivos realmente testados. Usar fixtures sintéticas com pacotes existentes, personalizados e textos no limite.
- [x] 3.2 Revisar o diff e executar os testes focados de catálogo, carteira e checkout relevantes, lint, typecheck, build e `openspec validate customize-credit-package-catalog --strict`. Registrar a evidência na mudança, incluindo a verificação de CSS e componentes diretamente substituídos.

## 4. Integração

- [x] 4.1 Cobrir a entrada em Créditos com compra ativa, preservando a navegação e abrindo o checkout quando o fotógrafo acionar a retomada no histórico. Validar com teste focado de carregamento e retomada.
- [x] 4.2 Reconciliar a cadeia Alembic 0137 com os gates de integração e fixtures que acompanham o head. Validar o novo elo, os gates de schema e a recusa dos executores históricos fora de sua janela aprovada.

## Workflow follow-up

- A implementação começa após revisão e aceite da proposta pelo proprietário, conforme `INSTRUCOES_EXECUTOR_CLAUDE_CODE.md`.
- A publicação exige autorização operacional específica. Sincronizar as specs principais e arquivar a change após revisão humana e conforme o fluxo definido no repositório.
