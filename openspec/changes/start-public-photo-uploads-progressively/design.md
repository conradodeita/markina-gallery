## Context

Na versão publicada `3b96ddb5`, a pasta pública pesquisada registrava zero fotos e recebia somente GETs durante a tentativa. No código, entre a consulta e o primeiro POST, o editor calculava todos os hashes e aguardava o eventual diálogo de repetição. O caso é reproduzível com arquivos sintéticos e a leitura do segundo arquivo em espera. A base confirmada da main para a correção é `78fce376`. Em uma tentativa posterior a API rejeitou as oito fontes com HTTP 422, sem gerar análise ou derivados, e liberou todas as reservas. O Pillow classifica os 1.019 arquivos do cartão como `MPO`, com uma entrada `Baseline MP Primary Image` e outra `Large Thumbnail (Full HD Equivalent)`.

## Goals / Non-Goals

- Antecipar o primeiro envio e distinguir preparo, leitura de arquivo e transferência no painel.
- Preservar a autorização explícita para conteúdo repetido, o acompanhamento por foto, a idempotência e o escopo dos lotes de notificação.
- Aceitar JPEG com miniaturas MPO no acervo do fotógrafo com a mesma validação financeira e as mesmas dimensões e restrições de acesso das demais fotos.

## Decisions

1. Consultar os fingerprints da pasta e conferir cada JPEG em sequência. Para conteúdo inédito, registrar e transferir o arquivo logo após o cálculo. Armazenar somente referências e fingerprints dos repetidos até a confirmação ao final da conferência. Isso mantém uma leitura de arquivo em andamento por vez.
2. Usar o SHA-256 já calculado na chave de armazenamento, com UUID próprio por intenção. Continuar usando o mesmo fluxo de cadastro, PUT e confirmação do servidor. Em concorrência, a ausência da autorização explícita continua sujeita à rejeição do servidor.
3. Somente a confirmação permite o envio das repetições. Informar a quantidade e o possível custo em carteiras finitas. O total final exclui os arquivos ignorados e as falhas continuam sinalizadas por foto.
4. Aplicar a conferência progressiva apenas às pastas públicas da etapa Imagens. As pastas de público restrito mantêm a revisão prévia e a abertura e o fechamento de lote para atribuições e notificações.
5. Compartilhar a classificação de fontes JPEG entre a API, a admissão em alta resolução e o provedor que lê os pixels da foto. Dentro de MPO, aceitar uma foto JPEG principal seguida somente de entradas de miniatura VGA ou Full HD. Conferir o limite de 40 megapixels da fonte em alta resolução antes de decodificar a imagem primária do MPO para o armazenamento. Derivados e alta resolução usam o quadro primário e continuam nas dimensões e limites configurados.
6. Armazenar o arquivo recebido byte a byte na política privada de fonte existente. O SHA-256, a idempotência e a confirmação financeira continuam associados ao arquivo completo. Um arquivo com miniatura auxiliar cria uma única foto. As validações de capa, referências faciais e demais tipos de mídia mantêm seus próprios contratos.

## Risks / Trade-offs

- A confirmação das repetições acontece após a conferência e as tentativas dos arquivos novos. Recusá-la ignora exclusivamente os repetidos.
- O tempo para ler o primeiro arquivo e os limites responsivos do serviço continuam determinando a latência e a vazão da transferência.

## Publicação coordenada

A inspeção somente leitura encontrou web, API e `face-index-worker` saudáveis no ambiente atual, com ingresso `https://markina.pickyourpic.com.br` pelo Nginx em `127.0.0.1:8080`. A web e a API publicadas são da revisão de produto `3b96ddb5`, schema `20261207_0135`. O indexador tem imagem própria e precisa usar a mesma regra de leitura de foto. O perfil de publicação somente API/web, isoladamente, deixaria os MPO aceitos sujeitos a rejeição na análise.

O plano de impacto zero sobre a infraestrutura compartilhada requer inventário atualizado e candidatos ARM64 verificados para web, API e `face-index-worker`, sem migration, alteração de portas ou troca de modelos e pesos. Preparar o indexador compatível com JPEG simples e MPO, preservar a fila e a imagem anterior, e colocar o indexador compatível em serviço antes de tornar a nova API apta a aceitar MPO. A troca de web e API segue o mecanismo protegido compatível com a revisão aprovada. A publicação preserva proxy, DNS, bancos, volumes, demais serviços e serviços de terceiros.

Se houver rollback depois de admitir arquivos MPO, restaurar primeiro a admissão anterior pela API e manter o indexador compatível até que o trabalho aceito possa ser concluído. A fila e as fontes duráveis permanecem sob a política existente.
