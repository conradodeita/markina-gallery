# Design

## Context

Ver proposal.md. A main publicada é dc3806c2, schema 0133, e a candidata inicial da UI é 6fbdc4a7 (PR draft #508, CI #1687 aprovado). A UI acrescenta somente a migration 20261204_0134_tenant_appearance_palette. O proprietário ainda está conferindo funcionalidades e apontou ausência do Monitor na prévia; a fixture não concedia as quatro capabilities técnicas esperadas. Corrigir a fixture não equivale a conceder acesso no servidor.

O deploy comum fixa 0126 em deploy-prod-app-services.sh e production_app_compose_bridge.py. A engine protegida B1 fixa 0133 e tem recibo published_verified encerrado. Os módulos de proveniência/modelos/journal já fornecem componentes reutilizáveis; o escopo de troca da B1 era api, web, worker e preview-adjustment-worker, com imagens preservadas dos três workers faciais. db/redis e infraestrutura compartilhada são preservados.

## Goals / Non-Goals

**Goals:** viabilizar uma operação pós-B1 delimitada, testável localmente e passível de revisão antes de autorização operacional. Preservar origem, manifests, locking, rollback de aplicação e recusa em estado incerto.

**Non-Goals:** reabrir B1, criar outra engine/worker, implementar 3.7c, ativar backup automático/Drive, converter carteira, lançar abertura histórica, ler dados reais durante desenvolvimento, mudar segredos ou publicar antes de aceite.

## Decisions

1. **Adaptador pós-B1 com identidade própria.** Reutilizar componentes independentes de schema para identidade, digests, modelo Compose, lock exclusivo e evidências. Quando uma função reutilizável estiver acoplada à B1, extrair apenas a operação comum com testes de caracterização e manter o adaptador B1 com as mesmas constantes e recusas. Não monkeypatchar constantes, reinterpretar recibos encerrados nem copiar a engine. Ampliar globalmente as allowlists foi rejeitado porque eliminaria a fronteira operacional revisada.
2. **Programa fixo 0133 → 0134.** Verificar head único, down_revision 0133 e hash do arquivo aditivo no artefato aprovado antes de conexão mutável. Upgrade nomeia 0134 explicitamente. 0134 em origem sem journal próprio não é replay válido. O recibo da B1 é proveniência anterior, não autorização da operação nova. Revisões futuras exigem outra reconciliação.
3. **Bundle do SHA exato e novo gate de main.** O CI #1687 comprova a candidata de UI no evento pull_request, mas não gerou artefato operacional nem executou preflight/release. O workflow dedicado separa preparação, inventário e execução; o ramo/ambiente protegido, main revisada, run/attempt, digests e fingerprint precisam corresponder. Alterações de UI, canal ou dependências exigem os checks afetados no novo SHA; reutilizar provas válidas da mídia/tenants quando seus inputs não mudarem.
4. **Inventário mínimo, completo e sanitizado.** Confirmar schema, domínios/portas atuais, bindings e capacidades dos nove serviços conhecidos, configuração/flags por fingerprint sem conteúdo secreto, filas e capacidade. Scope de troca permanece nos quatro serviços de aplicação. Qualquer incompatibilidade dos workers faciais retidos bloqueia a operação; não atualizar seus modelos/credenciais por conveniência. A origem pública permanece markina.pickyourpic.com.br, sem novos listeners, DNS, proxy ou certificados.
5. **Pausa e backup são pré-condições.** Reusar parada/retomada controladas e preservação das imagens originais; inventariar todos os escritores que precisam ficar pausados. Exigir backup recuperável da base compatível e não confundir o restore histórico 0126/run 46916820161 com compatibilidade automática de 0133/0134. Produzir qualquer backup operacional novo somente no escopo aprovado, mantendo scheduler desligado. Não restaurar o banco ativo.
6. **Recuperação aditiva.** Antes da migration, falha volta ao runtime inventariado por caminho aprovado. Após 0134, manter expansão e dados; retorno aos binários anteriores somente com compatibilidade demonstrada e autorização. O journal registra as fronteiras e recusa estados desconhecidos. Não downgrade, stamp, restauração automática nem repetição cega de operações.
7. **Gates de negócio independentes.** A conversão finita já implementada depende de quiescência e autorização próprias; o par histórico +N/−N aceito em conversa ainda exige change e implementação próprias. A publicação não escreve esses lançamentos nem declara concluídos 3.7c, arquivo frio real ou funcionamento automático do backup.

## CI do perfil pós-B1

### Regressão da consulta de legado

A CI #1691 delimitou uma regressão no orçamento existente de consultas de Vendas e pagamentos: a nova faceta de histórico legado acrescentou um EXISTS independente e elevou a carga sem filtros de 12 para 13 consultas. A correção da task 4.1 SHALL reutilizar `provider_payment_id` dos pedidos já carregados quando a consulta contém todo o histórico visível da conta. Quando pesquisa, cliente, galeria ou período restringirem o conjunto SQL, SHALL manter a consulta autoritativa tenant-scoped independente desses filtros. Filtros financeiros/provedor/método e paginação são aplicados posteriormente e MUST NOT restringir a evidência da faceta. Não ampliar o limite do teste, alterar pedidos/valores ou consultar outra conta.

Na retomada de 05/12, a CI #1690 da candidata `9a31ee3d` confirmou que o smoke genérico da imagem ainda chamava `_verified_config` da B1. A recusa `global_backup_image_revision_mismatch` em AMD64/ARM64 é o comportamento histórico correto quando a imagem tem head 0134. O smoke do target migrate da candidata SHALL chamar `post_b1_ui_migration.verified_config`, como o bundle dedicado já faz, mantendo o teste backend de recusa histórica e sem acessar banco. Não alterar o helper B1 nem seus pins para aprovar a imagem nova.

O lint dos scripts do host também apontou UP017 em duas chamadas `datetime.now(timezone.utc)`. Essas chamadas SHALL preservar compatibilidade com Python 3.10 do host; executar o lint desse grupo com `--target-version py310`, em vez de introduzir `datetime.UTC`, indisponível nesse runtime. As regras continuam ativas com o runtime mínimo correto, sem ignorar UP017 ou adicionar noqa. Nenhum comportamento de tempo, backup ou publicação muda.

### Preparação dos workers já publicados pela B1

No runtime B1 publicado, os dois workers de aplicação têm um marcador literal LANG em Config.Env e LANG nulo no modelo privado, pois a imagem fornece LANG por padrão e a publicação preservou sua ausência efetiva. A preparação pós-B1 e a prova de drenagem SHALL reconhecer somente esse marcador e somente nesses dois roles, com conferência do modelo e da ausência de valor concorrente. Derivar uma cópia normalizada somente para a prova semântica, mantendo a projeção de identidade original. Se a imagem candidata fornece LANG, preservar a exclusão explícita. Se ela não o fornece, preservar a ausência sem inventar uma exclusão. A validação comum e a recusa para outras chaves ou serviços permanecem estritas.

## Risks / Trade-offs

- Helpers compartilhados afetam o canal histórico → regressões devem provar recusa 0126/0133 inalterada e compatibilidade das evidências existentes.
- Nova imagem antes da coluna 0134 causa falha → não iniciar candidatos antes da verificação da migration; ensaiar falhas nas duas fronteiras.
- Restore antigo e inventário antigo não provam o estado atual → vincular prova compatível e fingerprint renovado à execução específica.
- UI incompleta ou fixture parcial → aceite visual permanece aberto. Monitor exige grant técnico independente de PlatformOwner; a prévia não modifica autorização real.
- Instalação de suporte no host pode ser necessária → prepará-la como etapa revisável; nenhuma escrita/configuração/credencial remota ocorre por autorização de trabalho local.

## Migration Plan

1. Concluir implementação e testes locais da operação pós-B1 com fixtures e namespaces sintéticos, preservar os canais históricos e obter revisão/CI do SHA final.
2. Concluir os esclarecimentos e ajustes da UI. Apresentar inventário atualizado, imagens, recursos, domínio/portas, pausa, backup e rollback antes de pedir autorização de instalação/deploy.
3. Somente após autorização: revalidar fingerprint, preparar suporte aprovado se necessário, preservar originais, confirmar backup e pausa, aplicar somente 0134, confirmar schema e publicar os quatro serviços delimitados.
4. Validar todos os serviços e HTTP local/HTTPS, sessão e telas autenticadas, igualdade das invariantes e ausência de efeitos nos gates independentes. Registrar recibo próprio ou falha com recuperação delimitada.
5. Conversão/abertura da carteira e ensaio seletivo têm sequências e autorizações próprias; não são executados automaticamente ao fim deste plano.

### Recuperação pós-B1 protegida

Um workflow manual dedicado separa inventário e aplicação e usa a aprovação production existente. O mesmo SHA autentica o programa recusado e a operação de recuperação. O estado de recuperação é vinculado ao inventário sob o lock comum por fingerprint e tem journal próprio, sem substituir a prova da tentativa original. A reabertura usa a verificação de reversão do proxy com o inventário recuperado, com os candidatos preservados parados comprovados individualmente. A prova sintética deve exercitar o canal até a reabertura. A autorização para implementação não inicia uma operação no servidor.
