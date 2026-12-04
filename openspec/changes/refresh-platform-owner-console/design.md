## Context

O Stitch retornou um projeto próprio, `Pick your Pic — Visual Redesign` (`14942044356996446740`), nenhum projeto compartilhado e 45 registros no catálogo, sendo 32 desktop e 13 mobile. Há zero referências explícitas ao console do proprietário. A tela Acesso à Plataforma é a entrada de autenticação para cliente/fotógrafo. Esta frente usa a linguagem visual aprovada, sem tratar a referência de fotógrafo como um desenho de operação global.

Em 28/11/2026, a inspeção local mostrou que os cartões adaptados ainda eram exibidos no `admin-frame` com navegação superior legada. O proprietário pediu a composição nova do protótipo também na Plataforma. O shell de fotógrafo existente fornece os tokens, a navegação lateral e o cabeçalho aprovados; a variante da Plataforma deverá reutilizar esses elementos com rótulos e atalhos próprios, sem apresentar a sessão como fotógrafo.

## Decisions

### Mapa das superfícies

| Origem | Escopo confirmado | Recorte atual |
| --- | --- | --- |
| `/admin/platform` e `ConsoleContent` | Uma rota global exclusiva, com 11 áreas funcionais: diretório, resumo, encerramento, liberação de endereço, suspensão/reativação, suporte ao TOTP, recuperação assistida, histórico de aceite, auditoria, editor dos Termos e armazenamento/recuperação. O atalho para créditos abre outra rota. | As 11 áreas estão cobertas pelos recortes descritos abaixo. |
| `/admin/credits` e `OwnerCreditOperations` | Uma rota compartilhada com experiência separada por capability. O proprietário gerencia pacotes, consulta carteiras, concede/revoga créditos e revisa compras. | Inventariado. |
| `/admin/system-monitor` | Grants técnicos próprios, distintos da propriedade. | Fora do console comercial. |

### Diretório e resumo

- `/admin/platform` usa a variante de proprietário do shell Dourado Claro. O cabeçalho aponta para a busca explícita do diretório, e o atalho secundário abre Créditos. No celular, a navegação recolhe sem ocultar os controles do Console. A shell pode ser montada antes da resposta de capability, mas o conteúdo protegido permanece condicionado ao `read_console` e inerte durante revalidação.

- `GET /api/admin/platform/console/capabilities` continua a controlar a montagem do console por `read_console`. Revalidar acesso continua ocultando e tornando inerte o conteúdo anterior.
- A lista inicia sem consultar tenants. `GET /api/admin/platform/console/tenants?q=&mode=&offset=&limit=` só é chamado após ação explícita, preserva os filtros e paginação e retorna somente os campos de identificação e estado existentes.
- `GET /api/admin/platform/console/tenants/{tenant_id}` fornece o resumo do tenant escolhido, com disponibilidade, encerramento, endereço, contagens e instante da observação. A interface não infere identidade de conta sem nome/e-mail nem mostra contagens antes de receber o resumo.
- Usar layout em cartões com título explícito de proprietário, uma coluna no celular e formulário alinhado no desktop. Exibir erros e vazio distintos. Os formulários de alteração de status, endereço e suporte preservam todos os controles, campos e endpoints.

### Auditoria e armazenamento externo

- `GET /api/admin/platform/console/audit` mantém consulta explícita. A lista destaca ação, resultado, momento, motivo e SHA-256 quando retornados, preservando a mesma ordem e os rótulos existentes.
- `GET /api/admin/platform/console/sources` mantém a distinção entre a autorização registrada do Drive, sua última observação e a disponibilidade atual. Arquivo e restauração aparecem como indisponíveis quando não há estado confirmado.
- O formulário de conexão preserva `POST /api/admin/platform/drive/connect/start`, reautenticação e validação do destino OAuth. O recorte não inicia conexão em testes de navegador nem altera estado ou credenciais.

### Termos e histórico de aceite

- Editar, ver a prévia e salvar rascunho ocupam um painel. Publicação explícita ocupa um painel separado, com aceite, senha e TOTP existentes. `/api/admin/platform/terms/{draft,versions,publish}` preserva os contratos e estados atuais.
- O protocolo por conta usa `GET /api/admin/platform/terms/acceptances/{tenant_id}`. Mantém a versão, conteúdo, identidades, UTC, ambiente e hash retornados. Campos e protocolos longos se adaptam em celular.

### Endereço e disponibilidade da conta

- Os formulários sensíveis têm painéis separados e mantêm as mesmas condições de exibição. Endereço reservado preserva `POST /api/admin/platform/console/tenants/{tenant_id}/hostname/activate`, SHA-256, confirmação, senha, TOTP, estado e hostname esperados e identificador de intenção.
- Suspensão e reativação mantêm `POST /api/admin/platform/console/tenants/{tenant_id}/status`, conferência do estado, senha e TOTP e identificador de intenção. Uma conta encerrada continua fora do controle comum. Recarregar o resumo após uma resposta preserva os dados atuais.

### Suporte ao autenticador e recuperação assistida

- Os dois painéis continuam consultados sob ação explícita. O suporte ao TOTP mostra apenas e-mail mascarado, autorização e estado devolvido. Preserva `totp-support` e `photographers/{admin_id}/revoke-totp` sob a rota do tenant, com versão, motivo, reautenticação e identificador da intenção.
- Em `access-recovery`, mantêm-se verificação de identidade externa, convite ao novo e-mail, estados de confirmação e conclusão pelo proprietário. A interface mostra somente contato mascarado e estados conhecidos, sem mostrar senha, link ou códigos.

### Encerramento e recuperação

- Apresentar status da conta, datas UTC, ciclo anterior, operações de recuperação e bloqueios a partir de `GET /api/admin/platform/console/tenants/{tenant_id}/closure`.
- Destacar a contagem do acervo já verificado e o total da operação de exclusão, quando houver lote válido. As quantidades e os estados da fila continuam derivados da resposta, sem previsão, progresso interpolado ou inferência de conclusão.
- Preservar a reautenticação, as frases, o consentimento e os contratos de solicitação, nova tentativa, recuperação, reabertura e redução cadastral. Os ensaios só usam respostas interceptadas, inclusive para ações que apagariam dados.

## Risks / Trade-offs

O diretório pode mostrar dados privados e somente monta após a mesma validação de acesso. O recorte limita-se à apresentação e reutiliza os estados autorizados, sem busca automática, cache, novo rastreamento ou ações em lote.
