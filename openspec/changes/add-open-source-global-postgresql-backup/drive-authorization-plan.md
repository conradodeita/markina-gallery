# Design

## Context

Plano da task 1.3 aprovado por escopo pelo proprietário em 28/11/2026: OAuth dedicado com `drive.file`, configuração na pasta local privada e canário sintético de até 1 KiB na subpasta própria. O plano ainda não foi executado. A interação no Console GCP está com o coordenador e o preflight Rclone com o Executor B; este registro não habilita runtime/backup no servidor, timer, restauração ou promoção do banco.

O proprietário escolheu `Meu Drive/Pick-your-Pic Backups` para o backup global e seu PC para a cópia recuperável de chave Restic/configuração Rclone. As metas escolhidas são RPO 24 h/RTO 8 h, ainda não medidas e sem SLA.

### Evidência já obtida

- O conector Google Drive encontrou exatamente uma pasta com o nome escolhido diretamente na raiz `Meu Drive`, não removida e com `shared=false`. Foram lidos somente metadados; o conteúdo e a ausência/presença de arquivos não foram verificados. O acesso do conector não comprova acesso pelo cliente OAuth do Rclone, identidade da conta ou permissão efetiva do worker.
- O diretório local escolhido existe. Dentro dele foi criada a subpasta `global-postgresql-recovery`, com herança desativada e ACL explícita para Conrado, SYSTEM e Administradores; o pai e seus arquivos/ACLs preexistentes foram preservados. Atualização de coordenação em 28/11/2026: o proprietário criou o cliente OAuth Desktop e o coordenador copiou seu JSON para essa pasta privada. Esta frente não abriu nem leu o arquivo, não registra seu conteúdo/identificadores e não o adiciona ao Git. O JSON do cliente não equivale a consentimento/token, remote Rclone funcional ou chave Restic recuperável. O caminho operacional completo permanece fora do Git.
- O pacote de backup fixa Rclone 1.76.0; segundo atualização de coordenação, o Executor B validou a origem/checksum oficial e prepara a configuração privada `drive.file`, sem consentimento ainda. Sua configuração e o material Restic permanecem externos ao Git e ao archive PostgreSQL. Não há remote funcional ou backup real nessa pasta.

## Goals / Non-Goals

O escopo aprovado é um ensaio mínimo de transporte na pasta escolhida, separado do arquivo frio e sem incluir qualquer linha de PostgreSQL ou byte de mídia real. Ele não instala runtime, não habilita scheduler, não usa o OAuth de mídia nem reintroduz Picker/Workspace aposentados. Não foi executado nesta frente; não autoriza produção, backup/restauração reais ou promoção do banco ativo.

## Decisions

### Proposta de autorização restrita

1. A autorização de escopo já foi concedida em 28/11/2026 e, conforme coordenação, o proprietário já criou o cliente OAuth Desktop dedicado ao backup global. Reutilizar somente esse cliente e confirmar projeto/conta antes do consentimento; não criar duplicata nem alterar clientes/escopos da mídia. Solicitar somente `drive.file` para o transporte proposto. O proprietário realizará o consentimento Google; nenhum token, segredo ou código deve ser enviado no chat.
2. Manter o mesmo `client_id` na configuração e no material de recuperação. Ele identifica o aplicativo, não a conta Google. Obter `user.permissionId` de `about.get` com o mesmo grant Rclone `drive.file` antes/depois da movimentação e comparar os valores, além da identidade exata da pasta. Esse campo serve à comparação pontual do canário; não se afirma garantia de imutabilidade vitalícia. Se não houver método suportado para obtê-lo com esse grant, manter o gate aberto, sem substituir por e-mail, nome ou sessão do conector. IDs operacionais ficam em configuração protegida, sem URLs, tokens ou IDs privados nos artefatos versionados. Se o contrato exigir OIDC `sub`, isso precisa de decisão e consentimento próprios; não ampliar o OAuth silenciosamente.
3. Criar pelo Rclone somente uma nova pasta vazia de ensaio na raiz do Meu Drive, registrando seu ID e a identidade da execução. Não adotar pasta preexistente por coincidência de nome. Em seguida, mover somente essa pasta nova para dentro de `Pick-your-Pic Backups`, por ação explícita do proprietário ou pelo conector autorizado, preservando o conteúdo e os pais de objetos não envolvidos.
4. Fixar `root_folder_id` ao ID da subpasta nova, preservado após a movimentação. Esse parâmetro é uma restrição operacional de caminho, não uma redução do escopo OAuth nem uma autorização de acesso à pasta existente.
5. Testar o mesmo grant após a movimentação: listar a nova raiz, criar um único canário sintético de no máximo 1 KiB, reler e comparar tamanho/SHA-256, remover somente o canário identificado e verificar a ausência. Não listar/abrir conteúdo de cliente, criar dump ou enviar cópia real. Capturar somente recibo sanitizado de resultado/instante/versões; não logar configuração ou saída bruta que contenha credenciais.
6. Somente depois de confirmar identidade, permissões e readback definir a configuração operacional final e sua recuperação fora do Oracle. O JSON do cliente OAuth já foi copiado para a pasta privada pela coordenação, segundo relato; seu conteúdo não foi aberto por esta frente. Consentimento/token, configuração Rclone e material de senha/chave Restic ainda não foram configurados/testados aqui. Qualquer material secreto deve permanecer fora do Git e ter ACL/custódia recuperável verificadas; esta proposta não declara a custódia concluída.

### Critérios de aceite do canário

- Mesmo aplicativo e `user.permissionId` obtido pelo mesmo grant confirmados antes/depois da movimentação; raiz final é exatamente a subpasta criada pela execução dentro do pai escolhido.
- Consentimento efetivo não ampliado para `drive`; nenhum fallback de conta, raiz ou credencial.
- Operações limitadas aos IDs criados pela execução; readback integral e ausência do canário comprovados, sem mudanças no conteúdo preexistente.
- Nenhum dump, chave Restic real, dado de cliente, mídia, worker/timer ou runtime de produção envolvido.
- Resultado incerto preserva evidência e impede avanço. Não remover por busca de nome, não esvaziar a lixeira e não aplicar limpeza genérica de pastas.

## Risks / Trade-offs

- `drive.file` é documentado para arquivos/pastas criados pelo aplicativo. A documentação consultada não comprova que mover a pasta por outro aplicativo preserva a autorização: o passo pós-movimentação é uma hipótese a testar, não uma garantia.
- `root_folder_id` não torna um token de escopo amplo restrito a uma única pasta. Não substituir `drive.file` por `drive` automaticamente se o canário falhar.
- Se a autorização restrita não funcionar, parar antes de qualquer backup e apresentar a evidência ao proprietário para escolher outro destino ou revisar o escopo separadamente. Preservar objetos preexistentes e limitar eventual limpeza à subpasta/canário da execução comprovada.
- Quota disponível, durabilidade, revogação/rotação e recuperação da conta continuam sem prova operacional. A configuração recuperável deve preservar a identidade do aplicativo e explicar como obter novamente acesso ao repositório; o canário não comprova recuperação após perda total do host ou revogação do app.
- Um novo `client_id` não comprova por si só a separação de identidade exigida pela delta entre backup e mídia. Conta, principal/grant e raiz efetivos precisam ser reconciliados com esse contrato antes da configuração operacional; o canário não fecha essa decisão nem autoriza reinterpretar a exigência.

## Open Questions

- O proprietário aprovou o escopo do ensaio e da preparação do cliente OAuth dedicado; o cliente/JSON foram criados/copiados conforme relato da coordenação. A confirmação de projeto/conta, interação no Console e consentimento Google ainda estão pendentes. Nenhum token foi obtido por esta frente.
- Identidade da conta, permissões efetivas, quota e sobrevivência do acesso após movimentação, a comprovar no ensaio autorizado.
- Comprovação da identidade separada do arquivo frio: cliente OAuth distinto não será tratado automaticamente como conta/principal distinto.
- Política final de custódia/rotação/revogação e prova de recuperação da configuração/chave fora do Oracle.
- Aprovação/configuração operacional, instalação/ativação e primeira cópia real continuam gates próprios, posteriores ao código/CI e ao bootstrap protegido.

## References

- [Rclone Drive e escopos na versão fixada](https://github.com/rclone/rclone/blob/v1.76.0/docs/content/drive.md).
- [Escopos de autorização do Google Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).
- [Criação e movimentação de pastas](https://developers.google.com/workspace/drive/api/guides/folder).
- [Consulta de identidade e capacidade por about.get](https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get).
