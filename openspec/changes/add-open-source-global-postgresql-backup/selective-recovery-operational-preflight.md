# Pré-condições do ensaio seletivo protegido

## Estado

A implementação e as provas locais históricas estão registradas em validation-results.md. A B1 foi publicada em main `dc3806c2` pelo run 47443911200, schema 0133; essa publicação está encerrada e não executou a fase de dados. A candidata local Stitch/Aparência inclui schema aditivo 0134 e nova prova sintética A/B, descrita em `../refresh-platform-owner-console/integration-b1.md`. Ainda não há imagem aprovada/CI de main dessa nova candidata nem execução seletiva pelo canal protegido. Este documento prepara a revisão operacional da task 3.7c, que permanece aberta.

## Inventário somente leitura — 04/12/2026

Nove serviços B1 saudáveis, código API e hotfixes correspondentes à main publicada. O diretório de configuração global tem modo 0700 e os três arquivos de repositório/senha/rclone são regulares 0600; o quarto arquivo `selective-ledger-dsn` está ausente. API e worker não possuem IDs GitHub App nem mount da chave privada. Backup e dispatch seletivo continuam desativados. A capacidade livre observada não substitui o inventário protegido/fingerprint da task 4.4.

O restore global isolado do run 46916820161 permanece válido no seu escopo histórico (schema 0126, cleanup verificado); não produz sozinho recibo seletivo no Console. A recuperação seletiva exige schema completo compatível entre snapshot e origem corrente e não migra automaticamente esse snapshot para 0133/0134. Reutilizar as provas válidas sem alegar compatibilidade inexistente.

## Inventário exigido antes da aprovação

- SHA de main e run/attempt da CI verde, hash do pacote e ID da imagem backup-worker com revision e build-target correspondentes.
- Inventário protegido de capacidade da task 4.4, fingerprint e instante. Dimensionar os limites existentes de PostgreSQL 768 MiB/1 CPU/PGDATA tmpfs 2 GiB e executor 1 GiB/1 CPU/tmpfs 128 MiB contra o tamanho do dump e os recursos compartilhados. Dois bancos coexistem no alvo. Recusar se esse envelope não comportar a cópia.
- Um único serviço Compose markina-gallery/db saudável, schema compatível, versão e major PostgreSQL, volumes persistentes identificados para preservação.
- Diretório de configuração do backup root:root 0700 e quatro arquivos regulares 0600 sem links. Custódia cifrada recuperável e destino aprovado são gates separados da task 1.3.
- Origem HTTPS aprovada do callback em markina.pickyourpic.com.br e ambiente production com revisão humana. A execução não publica portas, não altera DNS, Nginx ou certificados. O serviço publicado existente segue no mesmo domínio.
- Instalação GitHub App limitada ao repositório com Actions:write, chave privada no caminho fixo do dispatcher e conectividade de saída para GitHub/Drive e callback.
- Credential de leitura do banco em selective-ledger-dsn: loopback 5432 do serviço conferido, leitura de todo o acervo exigida pelo pg_dump e das tabelas do ledger/aprovador. Conferir por metadados de grants, sem registrar segredo. Nenhuma credencial foi provisionada por esta implementação.

## Sequência para revisão e autorização

1. Revisar a candidata integrada e sua proveniência documentada, preservar os três arquivos locais de fechamento B1 e obter CI do SHA exato. Quando apenas aguardando CI, parar e receber o resultado do proprietário. Merge e publicação operacional exigem aprovação própria.
2. A cadeia 0127–0133 já está publicada. A adição 0134 foi ensaiada localmente em PostgreSQL descartável com paletas de A/B, isolamento e cleanup verificados; produzir as imagens do mesmo SHA aprovado. O canal B1 encerrado recusa head 0134 e não deve ser reaberto; o canal convencional ainda fixa 0126. Preparar caminho protegido compatível antes de publicação. Manter scheduler e dispatch seletivo desativados.
3. Registrar e revisar o inventário acima. Apresentar ao proprietário o SHA, recursos, impacto e rollback antes de provisionamento ou execução. Ações em produção e configuração de credenciais exigem autorização explícita.
4. Preparar os dados sintéticos e a aprovação de recuperação. Antes de qualquer escrita, escolher o ambiente isolado de origem do ensaio. O controller atual confere o serviço fixo markina-gallery/db. Um ensaio que exige semear dados no banco ativo demanda plano e autorização próprios; não presumir essa permissão pela autorização de implementação.
5. Definir origem/snapshot de schemas compatíveis e obter/verificar o snapshot global pelo caminho aprovado. Alterar somente a fixture aprovada de A e B após a cópia. Aprovar A, snapshot e SHA pelo contrato administrativo existente com reautenticação; a UI atual do Console não tem formulário de restauração lógica por Tenant. A operação recebe vínculo ao primeiro run, sem reenvio em resultado incerto. Não interpretar o launcher fixo em markina-gallery/db como autorização para semear ou ler dados reais.
6. Conferir recibo autenticado, hashes/contagens do Tenant recuperado e do não-alvo e ausência dos executores, PostgreSQL temporário e volume de socket. Não há promoção no banco ativo.
7. Falha ou cancelamento mantém a operação sem sucesso. A etapa always repete limpeza apenas dos recursos identificados pela execução. Cleanup não verificado exige inventário do run, sem apagar recursos não reconhecidos. Schema expandido é preservado.

## Critério de encerramento

Marcar 3.7c e a task 3.7 somente após evidência do run protegido no candidato aprovado, recuperação de A e preservação de B, recibo íntegro no Console e ausência de todos os recursos temporários. Provas locais existentes são reaproveitadas enquanto seus inputs e ambiente permanecerem válidos.
