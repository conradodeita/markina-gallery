# Pacote revisável de escopo e provisionamento — 01/12/2026

## Candidata e decisão pendente

**Decisão recebida após a preparação:** em 01/12/2026 o proprietário autorizou a recomendação de transição coordenada para implementação local/CI. O trecho abaixo documenta a proposta que foi submetida; a decisão atual está no design e na lista B1 atualizada. Nenhum gate operacional foi concedido por essa autorização.

Fonte revisada: main fb404f891499a7689b61c1b2b26364e82c5407a8, CI 46783570600 success. Inventário de 213 paths e blobs em candidate-path-reconciliation-20261201.md, comparado à base ad2e7ec171657862b6293be5260c912c47a5c815. Não há imagem ou artifact de release aprovado por esta preparação.

O design vigente, Decisions 1/5, separa W1 de B1 e proíbe publicar o snapshot misto como unidade sob o manifesto atual. A main atual contém hotfixes, carteira finita e Rclone em arquivos API/worker/interface compartilhados; apenas adicionar os 101 paths à allowlist B1 transformaria o gate em autorização de escopo misto. Isso exige decisão explícita do proprietário antes de alterar o contrato executável.

Proposta recomendada para revisão: permitir uma **transição coordenada da candidata conjunta** pelo canal protegido B1, somente para o conjunto exato de paths/blobs inventariado. Preservar sem mudanças o gate API/web convencional. API, web, migrate e backup-worker usam o mesmo SHA final; o pacote conserva hotfixes e carteira finita, mas não converte a carteira real nem ativa arquivo Rclone ou rotina de backup. Arquivos de teste/spec/documentação são evidência de origem e não autorização para comandos remotos. A mudança da allowlist e os controles necessários deverão ter OpenSpec/testes/CI e revisão próprios após a decisão. Esta proposta não altera o contrato vigente.

Alternativa: manter a separação e construir candidatas distintas de W1/B1 com revisão das dependências e compatibilidade cruzada. Não criar cherry-picks/rebases ou remover código da main por inferência. A decisão de merge da PR 473 aprovou a integração local, não a exceção operacional de escopo.

## Plano de provisionamento para aprovação futura

1. Validar a conta/raiz já escolhida de Meu Drive/Pick-your-Pic Backups usando somente metadados, sem expor tokens; conferir a configuração Rclone específica do backup global. Não reutilizar configuração de mídia fria/Workspace ou presumir autorização a partir do nome local do arquivo. A origem pública do callback já aprovada pelo proprietário é markina.pickyourpic.com.br; não pedir novamente nem mudar destino.
2. Confirmar existência e recuperabilidade da senha Restic e do pacote de custódia nas duas localidades aprovadas. A pasta local global-postgresql-recovery contém arquivos Rclone; nenhum conteúdo foi aberto nesta etapa e a presença não prova senha Restic, identidade OAuth ou custódia. Se o repositório já existir, não gerar outra senha nem inicializá-lo; primeiro verificar compatibilidade com a chave autorizada. Pacote real age exige autorização específica; não enviar identity/chave em chat/GitHub/Git.
3. Somente após autorização explícita: provisionar /etc/pyp-global-postgresql-backup como root:root 0700, arquivos regulares root:root 0600 sem links: repository, restic-password, rclone.conf e selective-ledger-dsn conforme contrato do launcher. Não copiar credencial de outro projeto nem exibir valores. Resolver permissões/usuário leitor DSN pela política vigente antes de criar role ou conceder grants. Fazer escrita atômica, preservar qualquer estado encontrado e emitir apenas recibo sanitizado. Nenhuma dessas escritas está autorizada por este documento.
4. Formar artifacts imutáveis no SHA final aprovado e conferir digests/arquiteturas; obter inventário protegido vinculado ao mesmo SHA/fingerprint, diferente deste diagnóstico SSH. Revalidar modelos individuais de API/web/worker/preview/faciais, incluindo restart unless-stopped do worker, mounts/rede/memória e configurações atuais. Não aplicar Compose genérico.
5. Antes da janela: apresentar serviços/portas/impacto, backup recuperável e compatibilidade dos consumidores com a expansão; confirmar drenagem/quiescência. Infraestrutura de terceiros permanece intacta. A cadeia candidata é 0126→0127→0128→0129→0130→0131→0132→0133; parar na primeira falha, sem rollback destrutivo, downgrade ou restore automático da base ativa.
6. Publicar somente após aprovação do pacote exato; comprovar saúde, schema e revisão efetiva por componente. Manter destino/scheduler/despacho inativos até o ensaio operacional isolado e aprovação dos gates de ativação. Conversão real do proprietário tem preflight/autorização separados, sem saldo artificial ou débitos retroativos.

## Falha e recuperação

Antes de provisionar, ausência de diretório é estado conhecido e não falha a corrigir automaticamente. Configuração divergente/ausente, chave não recuperável, conta/raiz incompatível ou artifact não vinculado impede a ação dependente. Depois de expansão de schema, preservar dados/tabelas; rollback de código depende de compatibilidade demonstrada e dos recibos protegidos atuais de cada serviço. Não invocar operadores históricos de hotfix como rollback cego. Não excluir snapshots, fotos, filas ou recursos para satisfazer preflight.

## Estado desta preparação

Lista exata e plano concluídos; decisão de transição conjunta recebida, permitindo a alteração local da lista B1. Workflows/gate API-web e produção permanecem inalterados. Implementação/CI da lista continuam necessárias antes da revisão final. Provisionamento, OAuth, manipulação de segredos, publicação, migrations e ativação continuam exigindo autorização específica posterior, com materiais verificáveis.

## Etapa mínima pronta para autorização — 02/12/2026

Custódia encerrada e verificada; não repetir OAuth, senha ou ensaio age. Primeiro provisionamento proposto: somente criar /etc/pyp-global-postgresql-backup (root:root 0700) e instalar repository, restic-password e rclone.conf (arquivos regulares root:root 0600) a partir dos três arquivos privados já custodiados. Transporte autenticado SSH, conteúdo somente por canal privado, sem valores em logs/argv/Git. Antes da escrita, revalidar identidade do host e ausência do diretório/arquivos; se qualquer estado preexistente for encontrado, abortar sem substituir. Criar em staging privado no mesmo filesystem e publicar somente após conferir conteúdo e metadados; falha preserva material e produz recibo sanitizado.

Impacto desta etapa: nenhuma porta/subdomínio novo; nenhum serviço parado, reiniciado ou recriado; nenhuma migration, escrita no banco, inicialização Restic, agendamento, retenção ou envio de dump. Nenhum recurso de terceiros será alterado. Apenas três arquivos novos protegidos no host. Nenhuma remoção automática de configuração em caso de falha.

selective-ledger-dsn fica explicitamente fora desta primeira escrita: requer usuário de leitura e grants aprovados, sem reutilizar por inferência credencial administrativa ou de outro projeto. A ausência desse arquivo mantém o launcher seletivo indisponível e não será mascarada. GitHub App/chave e deployment também ficam fora. A autorização solicitada é estritamente para este provisionamento mínimo; o plano não concede a si próprio autorização.
