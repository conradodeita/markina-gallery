# Tasks

## 1. Base e revisão

- [x] 1.1 Identificar o ponto de integração em `origin/main` (`f9e293e1`), as rotas aplicáveis e as provas anteriores reutilizáveis. O design vincula as evidências locais de signup, recuperação e isolamento; `add-photographer-signup-portal/validation.md` distingue a prova longa de navegador opt-in dos testes automatizados aprovados.
- [x] 1.2 Obter revisão e aceite da proposta/especificação pelo proprietário conforme `INSTRUCOES_EXECUTOR_CLAUDE_CODE.md`. Aceite expresso do proprietário registrado nesta conversa em 13/12/2026.

## 2. Controle global e disponibilidade

- [x] 2.1 Adicionar a configuração global fechada via migration aditiva e os endpoints do proprietário. Validar acesso válido, sessão revogada, permissão ausente, origem/fatores inválidos, reenvio sem auditoria duplicada, ausência da linha e rollback caso a auditoria falhe. Confirmar em PostgreSQL descartável a migração a partir da revisão publicada e compatibilidade de leitura com a imagem anterior.
- [x] 2.2 Proteger início, verificação, setup e conclusão do cadastro, reusando fatores, serviços, tratamento de erro e retenção. Separar a liberação de produção da recuperação por e-mail. Validar abertura, bloqueios com configuração ausente ou host indevido, reabertura com prazos originais, cancelamento protegido e recuperação com cadastro fechado. Usar PostgreSQL descartável para provar as duas ordens entre fechamento e conclusão, preservação da conta já confirmada e ausência de efeitos parciais.
- [x] 2.3 Inserir o checkbox e o fluxo de save/reauth no card **Funcionalidades**, com feedback acessível e visível somente ao proprietário. Validar renderização, recarga, check/uncheck, erro de gravação, visibilidade por perfil e preservação do formulário de busca facial.

Validações registradas em [validation.md](validation.md).

## 3. Integração, operação e aceite

- [x] 3.1 Rodar regressões focadas das rotas de cadastro e recuperação, Configurações e console afetados, lint, typecheck, build, migração alterada e OpenSpec estrito. Revisar diff, segredos e evidências. Reutilizar provas do piloto 7.2 e 8.2c e das changes originais onde contrato, versão e ambiente permanecerem compatíveis. Ampliar a validação para regressões identificadas ou exigências da CI protegida.
- [ ] 3.2 Atualizar inventário de produção e rastrear evidência de cada requisito pré-tenants. Conferir DNS/TLS/rota canônica, Turnstile, envio e recuperação por e-mail, worker de retenção, backup/restore e arquivo frio/redownload/recuperação do fotógrafo proprietário. Conferir recuperação seletiva do tenant para a abertura comercial. Usar os recibos vigentes e identificar a menor prova faltante de cada gate. Preparar plano de impacto e rollback e obter aprovações separadas de publicação e configuração produtivas. A leitura da produção e os bloqueios estão registrados em [validation.md](validation.md). O procedimento para vincular o hostname legado do proprietário e as aprovações operacionais permanecem pendentes.
- [ ] 3.3 Após CI do SHA e publicação autorizada com o cadastro fechado, confirmar saúde, revisão do banco e controle do proprietário. Com as provas pré-tenants aceitas e após autorização específica, validar somente as lacunas reais em uma janela sintética no canal aprovado. Cobrir e-mail real, login no tenant, recuperação independente do checkbox e abertura/fechamento. Registrar a evidência e confirmar o estado final com o proprietário antes de abrir para uso geral.
- [ ] 3.4 Após o aceite humano e comprovação das tarefas aplicáveis, sincronizar as specs pertinentes e arquivar a change conforme o fluxo OpenSpec.
