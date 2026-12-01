# Pré-condições do ensaio seletivo protegido

## Estado

A implementação e as provas locais estão registradas em validation-results.md. Ainda não há SHA integrado, imagem aprovada desse SHA, CI de main correspondente nem execução pelo canal protegido. Este documento prepara a revisão operacional da task 3.7c.

## Inventário exigido antes da aprovação

- SHA de main e run/attempt da CI verde, hash do pacote e ID da imagem backup-worker com revision e build-target correspondentes.
- Inventário protegido de capacidade da task 4.4, fingerprint e instante. Dimensionar os limites existentes de PostgreSQL 768 MiB/1 CPU/PGDATA tmpfs 2 GiB e executor 1 GiB/1 CPU/tmpfs 128 MiB contra o tamanho do dump e os recursos compartilhados. Dois bancos coexistem no alvo. Recusar se esse envelope não comportar a cópia.
- Um único serviço Compose markina-gallery/db saudável, schema compatível, versão e major PostgreSQL, volumes persistentes identificados para preservação.
- Diretório de configuração do backup root:root 0700 e quatro arquivos regulares 0600 sem links. Custódia cifrada recuperável e destino aprovado são gates separados da task 1.3.
- Origem HTTPS aprovada do callback em markina.pickyourpic.com.br e ambiente production com revisão humana. A execução não publica portas, não altera DNS, Nginx ou certificados. O serviço publicado existente segue no mesmo domínio.
- Instalação GitHub App limitada ao repositório com Actions:write, chave privada no caminho fixo do dispatcher e conectividade de saída para GitHub/Drive e callback.
- Credential de leitura do banco em selective-ledger-dsn: loopback 5432 do serviço conferido, leitura de todo o acervo exigida pelo pg_dump e das tabelas do ledger/aprovador. Conferir por metadados de grants, sem registrar segredo. Nenhuma credencial foi provisionada por esta implementação.

## Sequência para revisão e autorização

1. Reconciliar o diff preservado da branch e sua proveniência. A worktree possui trabalho anterior do Executor A e composição visual. Produzir commits da change após revisão, publicar a branch e acompanhar CI. Merge e publicação operacional exigem aprovação própria.
2. Integrar migrations aditivas 0127–0132 com as demais frentes do candidato, ensaiar a cadeia em banco descartável e produzir as imagens do mesmo SHA. Manter scheduler e dispatch seletivo desativados.
3. Registrar e revisar o inventário acima. Apresentar ao proprietário o SHA, recursos, impacto e rollback antes de provisionamento ou execução. Ações em produção e configuração de credenciais exigem autorização explícita.
4. Preparar os dados sintéticos e a aprovação de recuperação. Antes de qualquer escrita, escolher o ambiente isolado de origem do ensaio. O controller atual confere o serviço fixo markina-gallery/db. Um ensaio que exige semear dados no banco ativo demanda plano e autorização próprios; não presumir essa permissão pela autorização de implementação.
5. Obter e verificar o snapshot global. Alterar somente a fixture aprovada de A e B após a cópia. Aprovar A, snapshot e SHA pelo Console. A operação recebe vínculo ao primeiro run, sem reenvio em resultado incerto.
6. Conferir recibo autenticado, hashes/contagens do Tenant recuperado e do não-alvo e ausência dos executores, PostgreSQL temporário e volume de socket. Não há promoção no banco ativo.
7. Falha ou cancelamento mantém a operação sem sucesso. A etapa always repete limpeza apenas dos recursos identificados pela execução. Cleanup não verificado exige inventário do run, sem apagar recursos não reconhecidos. Schema expandido é preservado.

## Critério de encerramento

Marcar 3.7c e a task 3.7 somente após evidência do run protegido no candidato aprovado, recuperação de A e preservação de B, recibo íntegro no Console e ausência de todos os recursos temporários. Provas locais existentes são reaproveitadas enquanto seus inputs e ambiente permanecerem válidos.
