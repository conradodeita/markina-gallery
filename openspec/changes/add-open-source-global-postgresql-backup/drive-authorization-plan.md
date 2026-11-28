# Design

## Context

Plano da task 1.3 aprovado por escopo pelo proprietário em 28/11/2026: OAuth dedicado com `drive.file`, configuração na pasta local privada e canário sintético de até 1 KiB na subpasta própria. Segundo atualização do coordenador em 28/11, o proprietário concluiu o consentimento e o token está na configuração privada; a mesma concessão permitiu observar um `permissionId` em `about.get`, sem registrar seu valor. O ensaio do canário não foi executado: a tentativa de criar a subpasta foi bloqueada pela revisão automática antes de qualquer comando Rclone, portanto nenhuma pasta ou canário foi criado. O preflight Rclone continua com o Executor B. Este registro não habilita runtime/backup no servidor, timer, restauração ou promoção do banco.

O proprietário escolheu `Meu Drive/Pick-your-Pic Backups` para o backup global e seu PC para a cópia recuperável de chave Restic/configuração Rclone. As metas escolhidas são RPO 24 h/RTO 8 h, ainda não medidas e sem SLA.

### Evidência já obtida

- O conector Google Drive encontrou exatamente uma pasta com o nome escolhido diretamente na raiz `Meu Drive`, não removida e com `shared=false`. Foram lidos somente metadados; o conteúdo e a ausência/presença de arquivos não foram verificados. O acesso do conector não comprova acesso pelo cliente OAuth do Rclone, identidade da conta ou permissão efetiva do worker.
- O diretório local escolhido existe. Dentro dele foi criada a subpasta `global-postgresql-recovery`, com herança desativada e ACL explícita para Conrado, SYSTEM e Administradores; o pai e seus arquivos/ACLs preexistentes foram preservados. Atualização de coordenação em 28/11/2026: o proprietário criou o cliente OAuth Desktop e o coordenador copiou seu JSON para essa pasta privada. Segundo atualização posterior, o consentimento dedicado `drive.file` foi concluído e o token foi guardado na configuração privada. Esta frente não abriu nem leu o JSON/token, não registra valores/IDs privados e não os adiciona ao Git. Esses fatos não provam remote Rclone funcional, escrita na pasta escolhida ou chave Restic recuperável.
- O pacote de backup fixa Rclone 1.76.0; segundo a coordenação, Executor B verificou a origem/checksum oficial. A configuração privada Rclone contém o token `drive.file`, mas ainda não tem `root_folder_id`. `about.get`, usando a mesma concessão, retornou um `permissionId` não vazio; seu valor não foi registrado, e não houve comparação após movimentação de pasta. A tentativa de `rclone mkdir` foi bloqueada pela revisão automática antes da execução, sem motivo específico registrado. Não existe subpasta de ensaio nem canário criado; remote funcional, backup real e leitura/escrita da pasta continuam sem prova.

## Goals / Non-Goals

O escopo aprovado é um ensaio mínimo de transporte na pasta escolhida, separado do arquivo frio e sem incluir qualquer linha de PostgreSQL ou byte de mídia real. Ele não instala runtime, não habilita scheduler, não usa o OAuth de mídia nem reintroduz Picker/Workspace aposentados. Não foi executado nesta frente; não autoriza produção, backup/restauração reais ou promoção do banco ativo.

## Decisions

### Proposta de autorização restrita

1. A autorização de escopo foi concedida em 28/11/2026; conforme coordenação, o proprietário criou o cliente OAuth Desktop e concluiu o consentimento dedicado `drive.file`. Reutilizar somente esse cliente e confirmar projeto/conta para qualquer operação seguinte; não criar duplicata nem alterar clientes/escopos da mídia. O token fica somente na configuração privada, não em chat, log, Git ou recibo.
2. Manter o mesmo `client_id` na configuração e no material de recuperação. Ele identifica o aplicativo, não a conta Google. A coordenação informa que `about.get`, com a mesma concessão, retornou `permissionId` não vazio; o valor foi omitido. A configuração Rclone privada ainda não tem `root_folder_id`; falta obter/comparar a mesma identidade após a criação/movimentação da pasta e confirmar a raiz exata. Esse campo serve à comparação pontual do canário; não se afirma garantia de imutabilidade vitalícia. Se não houver método suportado para obtê-lo com esse grant, manter o gate aberto, sem substituir por e-mail, nome ou sessão do conector. IDs operacionais ficam em configuração protegida, sem URLs, tokens ou IDs privados nos artefatos versionados. Se o contrato exigir OIDC `sub`, isso precisa de decisão e consentimento próprios; não ampliar o OAuth silenciosamente.
3. A criação da pasta de ensaio via `rclone mkdir` foi barrada pela revisão automática antes da execução; nenhuma pasta foi criada. Não contornar essa revisão nem repetir a mesma chamada por outro canal. Retomar somente depois de a coordenação resolver o gate por um meio suportado e permitido. Quando liberada, criar pelo Rclone somente uma nova pasta vazia de ensaio na raiz do Meu Drive, registrando seu ID e a identidade da execução. Não adotar pasta preexistente por coincidência de nome. Em seguida, mover somente essa pasta nova para dentro de `Pick-your-Pic Backups`, por ação explícita do proprietário ou pelo conector autorizado, preservando o conteúdo e os pais de objetos não envolvidos.
4. Fixar `root_folder_id` ao ID da subpasta nova, preservado após a movimentação. Esse parâmetro é uma restrição operacional de caminho, não uma redução do escopo OAuth nem uma autorização de acesso à pasta existente.
5. Testar o mesmo grant após a movimentação: listar a nova raiz, criar um único canário sintético de no máximo 1 KiB, reler e comparar tamanho/SHA-256, remover somente o canário identificado e verificar a ausência. Não listar/abrir conteúdo de cliente, criar dump ou enviar cópia real. Capturar somente recibo sanitizado de resultado/instante/versões; não logar configuração ou saída bruta que contenha credenciais.
6. Somente depois de confirmar identidade, permissões e readback definir a configuração operacional final e sua recuperação fora do Oracle. O JSON do cliente OAuth e o token foram copiados/guardados na configuração privada pela coordenação, segundo relato; esta frente não abriu nem leu esses arquivos/valores. O consentimento foi concluído, mas a configuração Rclone ainda não contém `root_folder_id`; remote funcional, leitura/escrita na raiz, chave/senha Restic e recuperação/custódia ainda não foram provados. Qualquer material secreto deve permanecer fora do Git e ter ACL/custódia recuperável verificadas; esta proposta não declara a custódia concluída.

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

- O proprietário aprovou o escopo do ensaio; segundo a coordenação, o cliente/JSON foram criados/copiados, o consentimento `drive.file` foi concluído, o token está na configuração privada e `about.get` retornou `permissionId` não vazio. Valores de token/identidade não foram lidos nem registrados por esta frente. A configuração privada Rclone ainda não tem `root_folder_id`. A tentativa de `rclone mkdir` foi bloqueada pela revisão automática antes da execução, sem motivo específico registrado; nenhuma pasta/canário existe.
- Ainda precisam ser comprovados projeto/conta/raiz exatos para o remote, criação e movimentação da subpasta própria, leitura/escrita, identidade/permissões efetivas após movimentação, quota e readback/hash do canário. Não há remote funcional nem backup real.
- Comprovação da identidade separada do arquivo frio: cliente OAuth distinto não será tratado automaticamente como conta/principal distinto.
- Política final de custódia/rotação/revogação e prova de recuperação da configuração/chave fora do Oracle.
- Aprovação/configuração operacional, instalação/ativação e primeira cópia real continuam gates próprios, posteriores ao código/CI e ao bootstrap protegido.

## References

- [Rclone Drive e escopos na versão fixada](https://github.com/rclone/rclone/blob/v1.76.0/docs/content/drive.md).
- [Escopos de autorização do Google Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).
- [Criação e movimentação de pastas](https://developers.google.com/workspace/drive/api/guides/folder).
- [Consulta de identidade e capacidade por about.get](https://developers.google.com/workspace/drive/api/reference/rest/v3/about/get).

## Decisão de custódia recuperável — 28/11/2026

O proprietário escolheu manter duas cópias recuperáveis da chave Restic e da configuração Rclone:

1. `C:/Users/Conrado/Documents/Pick-your-Pic Backups` neste PC.
2. `Meu Drive/Oracle-Production-Backups/Pick-your-Pic`.

Essa decisão de custódia é distinta do destino dos snapshots globais, que continua `Meu Drive/Pick-your-Pic Backups`. Nesta frente não foi acessado nem criado qualquer arquivo ou pasta; existência, ACL/permissões efetivas, proteção da cópia no Drive e recuperabilidade não foram verificadas. Não presumir que o OAuth Rclone `drive.file` acesse a pasta de custódia.

Antes de considerar a custódia completa, a cópia no Drive precisa de proteção apropriada e uma prova de recuperação que valide a mesma chave/configuração em ambiente isolado, sem imprimir, registrar ou versionar seus bytes/valores. O método concreto de proteção, verificação de acesso e procedimento de recuperação continuam pendentes; não copiar nem alterar material real por este plano.
