## ADDED Requirements

### Requirement: Publicação pós-B1 vinculada à revisão aprovada

O release pós-B1 SHALL exigir candidato revisado em main, CI aprovado do mesmo SHA, artefatos verificáveis e inventário protegido. A preparação SHALL permanecer sem efeitos de publicação. CI de pull request ou fixture visual MUST NOT substituir evidência operacional.

A saída de revisão do manifesto SHALL emitir uma única linha `release_manifest_sha256` com o digest validado, além da tabela de paths e blobs. Saída ausente, duplicada ou divergente MUST bloquear o resumo de revisão.

#### Scenario: Candidata muda após CI
- **WHEN** o SHA da candidata difere do SHA aprovado
- **THEN** a publicação é recusada antes de acessar o caminho mutável e exige CI correspondente

#### Scenario: Preparação concluída
- **WHEN** o pacote passa pelas verificações locais
- **THEN** seu recibo informa preparação, sem declarar deployment ou migration autorizados

### Requirement: Transição aditiva delimitada da Aparência

O canal pós-B1 SHALL aceitar somente 0133 → 0134 de Aparência com cadeia e imagem verificadas. Revisão divergente MUST impedir migration. Revisão 0134 preexistente SHALL exigir recibo próprio válido para retomada da mesma operação, nunca ser presumida como execução anterior bem-sucedida.

#### Scenario: Origem ou head inesperado
- **WHEN** a base não é 0133 ou a imagem possui head, parent ou conteúdo de migration divergente
- **THEN** o canal recusa a execução sem upgrade genérico, stamp ou downgrade

#### Scenario: Interrupção após migration
- **WHEN** a mesma operação possui evidência íntegra de que aplicou 0134
- **THEN** a retomada revalida estado e proveniência antes de avançar, sem repetir a migration nem alterar outro schema

### Requirement: Preservação dos canais históricos

Os gates do canal comum em 0126 e da B1 encerrada em 0133 SHALL continuar recusando candidatas fora de seus contratos. A publicação pós-B1 MUST ter identidade e evidências próprias, sem reabrir o run encerrado, alterar seus recibos ou substituir constantes para contornar verificações.

#### Scenario: Candidata 0134 usa canal antigo
- **WHEN** uma imagem 0134 é enviada ao helper B1 ou ao canal comum incompatível
- **THEN** ambos preservam a recusa anterior ao acesso mutável

### Requirement: Autorização operacional vinculada ao inventário atual

O release SHALL apresentar SHA, digests, schema, serviços, domínio, portas, capacidade, impacto e rollback antes de autorização humana explícita. A etapa mutável SHALL revalidar o fingerprint e o estado inventariado; divergência ou inventário parcial MUST abortar antes de parar serviços ou alterar banco.

#### Scenario: Infraestrutura muda após aprovação
- **WHEN** qualquer binding ou observação protegida diverge do inventário aprovado
- **THEN** a execução recusa a autorização antiga e exige novo inventário

### Requirement: Escopo dos serviços pós-B1

A publicação SHALL limitar troca de aplicação a api, web, worker e preview-adjustment-worker comprovadamente pertencentes ao Pick-your-Pic. Os demais serviços SHALL preservar imagens, configurações e dados inventariados; parada e retomada de escritores exigem escopo explícito. Recursos de terceiros MUST permanecer inalterados.

#### Scenario: Escritor não reconciliado
- **WHEN** um serviço que acessa o schema não tem compatibilidade comprovada com 0134
- **THEN** a publicação é bloqueada, sem ampliar a allowlist por inferência

### Requirement: Migration sob pausa e proteção verificadas

A migration SHALL exigir backup recuperável compatível, escritores identificados e pausa controlada com filas preservadas. Trabalho ativo, timeout, identidade incerta ou parada não confirmada MUST impedir avanço. O procedimento SHALL executar somente a operação de schema explicitamente aprovada.

#### Scenario: Falha anterior à migration
- **WHEN** backup, pausa ou qualquer pré-condição falha
- **THEN** a execução preserva o schema e recupera somente o runtime inventariado por caminho autorizado

### Requirement: Recuperação de aplicação preserva expansão aditiva

Após 0134, uma recuperação de aplicação SHALL usar binários cuja compatibilidade com a expansão esteja comprovada e preservar coluna, paletas e histórico. O canal MUST NOT executar downgrade, restaurar o banco ativo ou apagar ledger/mídia automaticamente para recuperar serviços.

#### Scenario: Aplicação falha após expansão
- **WHEN** healthchecks falham depois da migration confirmada
- **THEN** o canal registra a falha e usa somente o caminho autorizado de recuperação de aplicação, conservando dados e evidências

### Requirement: Domínios operacionais permanecem independentes

A publicação da UI MUST NOT ativar scheduler, destino, dispatch seletivo, credenciais, conversão de carteira ou lançamentos de abertura por consequência implícita. Essas operações SHALL exigir escopo, pré-condições e autorização próprios.

#### Scenario: Release saudável da UI
- **WHEN** a nova UI e seus serviços passam nos healthchecks
- **THEN** as flags e a configuração de backup permanecem no estado aprovado e não é declarada conclusão de 3.7c, recuperação fria real ou abertura do ledger

### Requirement: Ausência explícita de LANG nos workers da B1

O preparador pós-B1 SHALL preservar a ausência efetiva de LANG quando o modelo dos workers de mídia e de ajuste de prévias comprova a exclusão e o Docker registra LANG sem valor. A prova SHALL usar a configuração efetiva derivada e vincular o modelo à identidade bruta dos containers. Marcador avulso em outros serviços, variável avulsa inesperada ou LANG simultaneamente definido MUST impedir a preparação.

#### Scenario: Worker B1 preserva ausência de LANG
- **WHEN** o modelo protegido e o runtime comprovam a exclusão de LANG
- **THEN** o novo modelo mantém LANG ausente e o preflight preserva o fingerprint do original

### Requirement: Encerramento do release por evidência e aceite

O canal SHALL registrar saúde dos serviços, schema, continuidade local/HTTPS e validação autenticada das telas antes de declarar publicação verificada. A revisão visual SHALL registrar ajustes pendentes; HTTP 200 sem sessão ou estado simulado MUST NOT substituir aceite funcional.

#### Scenario: Proprietário aponta ajuste visual
- **WHEN** a conferência identifica funcionalidade ou apresentação a esclarecer
- **THEN** o aceite visual permanece aberto e os pontos são reconciliados antes de declarar a UI aprovada

### Requirement: Recuperação protegida após troca parcial em 0134

O canal pós-B1 SHALL separar inventário de leitura e aplicação. O inventário SHALL autenticar a publicação recusada, journal, schema 0134, manutenção e todos os containers. A aplicação SHALL revalidar a aprovação e o fingerprint sob o lock comum antes de qualquer mutação. Estado ambíguo, inventário divergente ou tentativa anterior de recuperação MUST causar recusa.

#### Scenario: Recuperação autorizada

- **WHEN** o fingerprint corresponde ao estado observado e a recuperação foi aprovada no ambiente protegido
- **THEN** o canal preserva os candidatos pelos IDs, retorna os originais, verifica saúde, schema e peers, e só então reabre o proxy e emite recibo próprio

#### Scenario: Inventário alterado ou autorização ausente

- **WHEN** a autorização não corresponde ao fingerprint atual ou há um candidato sem identidade comprovada
- **THEN** o canal recusa antes de alterar os containers e preserva os journals e a manutenção
