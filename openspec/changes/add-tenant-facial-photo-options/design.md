# Design

## Context

A seção administrativa usa links por âncora e grupos expansíveis. O painel facial já usa um seletor JPEG separado da captura guiada com `getUserMedia` e conversão do quadro para JPEG. Atualmente, as duas ações compartilham o mesmo endpoint de referência, e o painel perde o tipo de ação antes do envio. O clique em região inicia uma requisição separada e o painel compartilhado acompanha o resultado. A main de referência é `a663605a`. O head de schema observado no repositório é `20261207_0135`.

## Goals / Non-Goals

- Oferecer duas preferências persistentes, independentes e isoladas por tenant, respeitando a experiência atual como padrão.
- Atualizar a ação disponível no cliente e validar a preferência no servidor, inclusive para sessões que abriram a tela antes da alteração.
- Preservar os fluxos de clique, consentimento, processamento, resultado e retenção. A mudança não atesta origem física nem bloqueia controles de captura externos à aplicação.

## Decisions

1. Usar dois campos booleanos não nulos no tenant, com default de banco e aplicação igual a verdadeiro. Expor leitura e gravação administrativas autenticadas na mesma origem. Resolver o tenant a partir da sessão e do vínculo administrativo ativo, usar a auditoria do projeto e manter estado de carregamento, edição e gravação separado das outras seções.
2. Fornecer os dois valores pelo endpoint autenticado de disponibilidade facial da galeria. Reutilizar `library` e `camera` para carregar no cliente a ação associada ao arquivo selecionado e enviar seu identificador no pedido de referência. Preservar `reference_source=upload` para os dois caminhos e `indexed_region` para região. O identificador do caminho é uma declaração do cliente, não prova de procedência. Validar o caminho antes da leitura e persistência aplicacional da referência e revalidar sob o lock de tenant já usado na admissão, usando o valor atualizado. A gravação administrativa segue a mesma ordem de lock.
3. Oferecer a captura guiada com a câmera existente quando habilitada e manter o seletor quando permitido. Usar mensagem de indisponibilidade de câmera adequada às ações disponíveis. Alguns seletores nativos podem oferecer a câmera do sistema ao usuário, mesmo sem o atributo HTML `capture`. O botão de câmera do Pick-your-Pic usa captura guiada e seu bloqueio se limita ao fluxo da aplicação. Em modo só câmera, nenhum seletor de arquivos é oferecido pela aplicação.
4. Exibir a frase no ponto atual da ação de referência em modo só rosto, quando o recurso por região estiver disponível. Preservar feedback de indisponibilidade que já se aplica ao índice ou ao vínculo. Continuar acompanhando busca por região e consultas já admitidas com origens de foto. Se o modo escolhido acabou de ser desabilitado, tratar a recusa como mudança de preferência, usando código estável distinto de falha de sessão e atualizando os controles, sem invalidar resultados existentes.
5. Preservar clientes antigos na passagem de versões enquanto ambas as opções estiverem ligadas. Uma requisição sem canal em tenant com restrição precisa recarregar e usar o frontend atualizado. Sem identificação válida, não é possível aplicar corretamente as opções independentes.

## Risks / Trade-offs

Revisão local: uma recusa por preferência SHALL atualizar a disponibilidade pelo mesmo ciclo de atualização existente do painel, preservando a verificação do contexto opaco de sessão. Uma preferência alterada na mesma sessão não limpa resultado; troca de identidade ou perda de autorização mantém a invalidação de privacidade existente. Não alterar o motor ou os workers para aplicar essas preferências.

- A API aplica a preferência ao canal informado e o cliente oficial respeita o canal correspondente. Uma aplicação web não pode comprovar se o arquivo veio de câmera física, biblioteca, câmera virtual ou cliente modificado.
- Alterar a preferência afeta novas admissões. Cancelar automaticamente buscas já aceitas exigiria uma mudança distinta na retenção e no fluxo de consentimento.
- A nova revisão aditiva exige compatibilidade do schema durante a troca. Contratos históricos fixados em 0135 ficam preservados.

## Migration Plan

Adicionar revisão após o head 0135 do repositório e validar em PostgreSQL isolado a preservação dos tenants existentes, os defaults e a compatibilidade com o runtime anterior durante a expansão. Medir e programar a expansão protegida conforme o inventário de produção e sua revisão operacional. Nenhuma alteração no schema de produção integra a autorização desta change de desenvolvimento.
