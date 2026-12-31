# Tasks

## 1. Configuração e incorporação

- [x] 1.1 Persistir configuração desativada por padrão e expor os controles no editor da galeria. Testar galeria legada, origem HTTPS inválida, associação indevida a outro tenant e restrição ao modo Padrão.
- [x] 1.2 Servir o modal por rota dedicada e gerar o trecho com botão independente para o link atual. Testar cabeçalhos efetivos, origem permitida e recusada, bloqueio do iframe e regressão de acesso direto. Documentar no painel como copiar e remover o trecho.

- [ ] 1.3 Avisar antes de substituir o link e oferecer o novo trecho após a troca. Verificar a instrução ao voltar ao painel e a cópia do trecho atualizado.

## 2. OTP e sessão

- [x] 2.1 Integrar o modal ao OTP contextual existente. Testar pedido, reenvio, limites, respostas neutras, OTP expirado e revogação durante o fluxo, incluindo ineligibilidade após mudança de modo.
- [x] 2.2 Concluir a sessão no Pick-your-Pic e aplicar o vínculo à galeria correta. Testar cliente novo e já vinculado, destino da galeria com múltiplos vínculos, expiração e consumo concorrente da autorização, troca de origem, desativação, rotação do link, isolamento entre contas e ausência de dados sensíveis no site hospedeiro e nos registros do piloto.

- [x] 2.3 Enviar o OTP ao completar o campo e tentar abrir a galeria após validar o código. Testar código inválido, navegação automática e botão **Continuar para a galeria** quando a navegação é bloqueada, sem novo OTP enquanto a autorização estiver válida.
- [x] 2.4 Confirmar a troca somente se houver sessão ativa de outro cliente. Testar sessão ausente ou da mesma identidade, confirmação, cancelamento e abandono. Verificar que cadastro, vínculo e efeitos de primeiro acesso só ocorrem na conclusão, sem duplicação por repetição.

- [x] 2.5 Verificar que o OTP válido deixa a entrada pendente enquanto a troca de conta aguarda confirmação. Testar expiração antes de continuar e durante a confirmação, nova solicitação de OTP e acesso pelo link direto válido. Confirmar que a tentativa expirada preserva a sessão anterior e não produz cadastro, vínculo ou registro de primeiro acesso.

- [x] 2.6 Verificar localmente a preservação da sessão administrativa, reutilização da sessão da mesma identidade e a política aplicada quando o cookie da sessão do app está em contexto separado.

## 3. Validação do piloto

- [x] 3.1 Executar verificações integradas com dados sintéticos e registrar versão, ambiente e resultados dos testes aplicáveis, lint, typecheck e build.
- [ ] 3.2 Após autorização operacional e de publicação no site, validar em Safari iOS e Chrome Android. Registrar evidência de que um visitante novo inicia no site autorizado, confirma um único OTP, chega à galeria correta e consegue usar o link direto com o modal bloqueado. Confirmar que a desativação impede novas autenticações incorporadas e mantém o link direto funcional enquanto ele estiver válido.
- [ ] 3.3 Validar no site piloto a abertura automática e a continuação manual após bloqueio da navegação. Ensaiar uma troca autorizada de link, verificando o aviso, a republicação pelo fotógrafo e o funcionamento do novo modal e do botão direto.
