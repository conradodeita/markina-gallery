## Context

O portal oferece a escolha após verificação de e-mail. A infraestrutura wildcard já passou pelo aceite operacional.

## Goals / Non-Goals

Eliminar a aprovação individual para escolhas novas e avisar o proprietário. Preservar reservas antigas e o Console para sua gestão.

## Decisions

A transação existente grava o host pronto e a evidência de ativação automática. A autenticação bem-sucedida no próprio host, com ou sem TOTP, serializa o enfileiramento por inscrição. O worker valida o destino contra o e-mail verificado do proprietário atual. O aviso contém o subdomínio e não inclui credenciais nem o e-mail do fotógrafo. A fila existente aplica a política de entrega e tentativas.

## Risks / Trade-offs

API e worker devem ser publicados juntos ou com o worker primeiro, para que o aviso novo seja reconhecido. O ensaio privado deve confirmar a rota wildcard e o recebimento antes da promoção.

## Inventário protegido

O inventário somente leitura vincula o candidato c2c6fe53 aos três digests aprovados e ao estado da API, frontend, worker, proxy e NPM. O recibo contém hashes da configuração em vez de credenciais. O executor não aplica a publicação.

O workflow dedicado SHALL exigir revisão do ambiente production, execução na main e CI verde do candidato e do código operacional antes de executar o inventário via SSH com host conhecido.

## Preparação da publicação

A preparação SHALL verificar a execução bem-sucedida do inventário protegido na main e comparar o fingerprint aprovado com uma nova leitura no Oracle. Divergência SHALL impedir a emissão do recibo. Esta etapa produz somente o recibo para a publicação posterior.

A pré-validação do publicador SHALL exigir um recibo único de preparação protegida, validar os três digests e recalcular o fingerprint antes de conferir novamente o Oracle.

A troca do worker SHALL vincular separadamente os digests anterior e candidato. O executor SHALL drenar o consumidor ativo antes de iniciar o substituto e preservar o anterior para reversão.

A orquestração conjunta SHALL verificar a saúde do worker candidato antes das rotas. Se a reversão das rotas não puder ser confirmada, SHALL manter o worker candidato enquanto houver possibilidade de tráfego na API nova.

O adaptador de publicação SHALL conferir o fingerprint atual e os digests da API, frontend e worker antes de chamar a sequência de troca.

A preparação dos modelos SHALL reutilizar o proxy ativo verificado e substituir apenas os upstreams internos da API e do frontend pelos aliases privados do candidato.

A preparação privada SHALL usar o lock, o journal e as sondas do executor de preparação existente. O candidato de subdomínio SHALL usar o próprio inventário e os próprios aliases, preservando as rotas e o worker ativo durante esta etapa.

A entrada GitHub SHALL usar a main revisada, o ambiente protegido production, a CI do produto e a pré-validação aprovada para preparar os contêineres privados no Oracle.

A publicação SHALL derivar as duas alterações de configuração do NPM de arquivos cujo conteúdo corresponda aos hashes aprovados no inventário. A geração do plano não altera o NPM.

O adaptador SHALL montar e validar as alterações das rotas antes de chamar a troca do worker. A sequência SHALL usar os arquivos conferidos na escrita condicional e na reversão.

A entrada de publicação SHALL vincular o recibo de preparação privada, revisar novamente o inventário sob lock e verificar a chegada de tráfego aos candidatos antes de concluir. O worker SHALL preservar a configuração de retenção.

A publicação SHALL informar a etapa da recusa com rótulos fixos, sem expor exceções do host ou credenciais. A leitura autenticada do NPM SHALL distinguir recusa de autenticação e indisponibilidade da rota.

A publicação da melhoria visual SHALL inventariar o frontend atualmente referenciado pelo proxy e vincular a imagem web aprovada, mantendo a API e o worker no inventário de preservação.

A substituição web SHALL validar o fingerprint sob lock, preservar o frontend anterior e restaurá-lo se a imagem nova falhar na verificação. O proxy continuará usando o mesmo alias interno.

O workflow web SHALL usar revisão no ambiente production, CI do candidato e do executor, lock de publicação e sondas no portal, Markina e wildcard. A verificação SHALL confirmar a identidade do frontend servido e a preservação dos serviços pares.

A publicação do bloqueio de novos uploads SHALL trocar apenas a API. O executor SHALL vincular a CI do PR #594 integrada à main, o digest da imagem ARM64 e o inventário atual ao fingerprint aprovado no ambiente production. A troca SHALL preservar frontend, worker, proxy e banco. O proxy da aplicação SHALL recarregar a configuração existente para resolver o novo IP da API. Caso a verificação falhe, o executor SHALL restaurar a API anterior e verificar as rotas novamente.
