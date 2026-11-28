# Design

## Context

A rota de upload do fotógrafo já tem um gate backend de onboarding antes de registrar a nova foto e antes de transferir bytes. A interface atual inicia processamento em lote e, ao receber erro por arquivo, mantém o loop em andamento. O aviso global só recebe um evento depois da resposta do servidor. A API de onboarding expõe status, texto/versionamento de Termos e as rotas de aceite real e local de teste.

O editor de galerias e seu teste estão em alteração na frente #458. A worktree desta change parte de origin/main e não altera a worktree ou diff da #458.

## Goals / Non-Goals

**Goals:**
- Consultar status antes de iniciar registro ou transferência de qualquer arquivo.
- Mostrar texto real, versão, checkbox desmarcado e aceite explícito na mesma tela.
- No 409 de corrida, interromper imediatamente a sequência de upload antes de processar outro arquivo.
- Após sucesso, manter a seleção disponível quando o formulário não iniciou envio e exigir retomada manual; nunca autoenviar.
- Manter perfil, tenant, versão e ambiente validados pelo servidor.

**Non-Goals:**
- Não alterar backend/API, dados, schema, migrations, publicação dos Termos ou produção.
- Não alterar a regra de compra de créditos sem aceite vigente.
- Não guardar fotos em localStorage, IndexedDB ou no componente do modal.
- Não editar a worktree da #458 nem o arquivo compartilhado de integração.

## Decisions

0. Decisão do proprietário em 28/11/2026: `backend/app/photographer_terms_default.md` foi aprovado como texto final inicial para o lançamento. Essa decisão não representa revisão jurídica e não substitui identidade validada do provedor, publicação versionada/reautenticada ou registro do aceite. O diálogo SHALL sempre consumir a versão publicada efetivamente retornada pela API; não embutir nem usar o arquivo default como fallback.
1. Fazer o preflight no submit do formulário antes de fazer hashing, chamar endpoint de registro, reservar crédito ou criar lote. O status precisa comprovar perfil completo, Termos disponíveis e aceite vigente para seguir. Se aceite estiver ausente, abrir o diálogo e encerrar a chamada mantendo os arquivos no input de arquivo.
2. Distinguir a resposta 403 esperada de conta legada: backend /admin/onboarding exige uma candidatura ativa; sem ela, contas legadas permanecem sob o guard existente. A resposta 403 não será tratada como aceite de Termos nem mudará o guard do servidor. Falhas de rede/servidor e respostas sem formato válido bloqueiam o submit e oferecem Configurações.
3. Consultar `GET /api/admin/onboarding` antes de iniciar o upload e buscar texto integral/versão em `GET /api/admin/onboarding/terms` com cache desabilitado. Usar o endpoint publicado ou a rota local já marcada pelo servidor como test-only. O servidor permanece autoridade final de versão e ambiente.
4. Tratar gate 409 de onboarding como erro tipado tanto no cadastro quanto na transferência do JPEG. O helper compartilhado `uploadJpeg` recebe uma opção aditiva para suprimir o aviso global somente no editor, preservando a notificação padrão dos demais consumidores. O primeiro 409 interrompe o loop antes de iniciar outra foto; o editor revalida o estado e abre o diálogo quando o aceite falta.
5. Depois de aceite confirmado, mostrar a confirmação no próprio diálogo; o fotógrafo fecha por ação explícita e seleciona ou submete manualmente. Não persistir File em outro estado. Se o fallback 409 encerrou um upload já iniciado, o formulário atual pode ter sido resetado no fim do fluxo e o fotógrafo seleciona os arquivos novamente.
6. A consulta de status retorna 403 quando a sessão não tem cadastro ativo de fotógrafo SaaS. Preservar a compatibilidade legada nesse caso; a autorização de upload continua sendo aplicada pelo endpoint atual. Outros status HTTP, falhas de rede, respostas inválidas ou Terms indisponíveis bloqueiam o envio e oferecem Configurações.

Alternativa considerada: abrir um modal de aceite somente após 409 sem interromper o loop. Rejeitada: enquanto o usuário lê, tentativas dos arquivos restantes poderiam continuar; após o aceite, uma delas poderia passar e enviar sem ação manual.

## Riscos / Trade-offs

- O endpoint de status retorna 403 quando `_context` não encontra cadastro ativo de fotógrafo SaaS. O tratamento legado preserva o comportamento existente, enquanto falhas reais de rede/servidor em tenants SaaS ficam bloqueadas.
- Uma atualização de Termos entre preflight e registro/transferência aciona o fallback 409. A interrupção do loop é necessária para impedir que um aceite durante a leitura reabra operações já iniciadas. Se outro gate estiver pendente, a interface mantém o lote interrompido e oferece Configurações.
- A implementação toca o editor, também editado na #458. Ela ocorre somente nesta branch/worktree isolada baseada em `main`; não altera a branch nem a worktree da #458. A futura integração pode exigir resolução de conflito textual nesse arquivo.

## Migration Plan

Sem mudança de API, schema ou migration. Publicação depende de branch/PR separada, validação local e revisão normal; nenhum deploy faz parte desta change.
