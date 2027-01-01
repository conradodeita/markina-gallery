# Design

## Context

O inventário observado usa schema 0138, proxy interno separado da borda NPM e quatro componentes sob promoção. O pacote aprovado inclui API, web, worker, migrate e Nginx.

## Goals / Non-Goals

Definir transições revisáveis sem acesso ao host. O ensaio não valida compatibilidade de imagens reais ou comportamento da borda.

## Decisions

- Modelar a ordem de operações com um adaptador injetado e exercitá-lo apenas com fixtures sintéticas.
- Conferir inventário e recuperação antes de drenar. Depois da tentativa de expansão, reconciliar o schema efetivo. Preservar 0139 nas reversões compatíveis e isolar o tráfego quando houver dúvida.
- O adaptador do host deverá acrescentar comprovação do recibo, lock exclusivo, journal durável, identificação de todos os escritores, gate de compatibilidade das imagens exatas e operações delimitadas por identidade.
- Validar offline a associação entre arquivos obtidos no canal protegido e o conjunto de imagens que um futuro ensaio deve verificar. Esta validação de arquivos não autentica um recibo externo nem substitui a validação de sua proveniência pelo adaptador do host. A compatibilidade exige schema, fingerprint e IDs de imagem coincidentes, com resultados verificáveis no ensaio sintético.
- Preparar um exportador de um único papel por chamada, sem escrita no host. O futuro canal protegido deverá fixar o código verificado, a identidade do destino, os IDs permitidos e a aprovação da transferência fora do script. O exportador revalida o inventário, só executa inspeção e `docker image save` e transmite gzip. O runner deve descartar a saída se a coleta pós-exportação divergir ou a execução falhar. Revisar a proveniência das imagens e a presença de segredos em camadas antes da autorização, pois a ausência de volumes no arquivo Docker não comprova ausência de segredos na imagem.

- Receber a saída em um arquivo temporário privado do runner GitHub descartável ARM64. Somente carregar a imagem depois da saída bem-sucedida do transporte, que inclui a verificação final do exportador. Exigir que o ID esperado esteja ausente antes da carga e conferir o ID e a plataforma depois dela. Apagar o arquivo temporário em qualquer resultado. O runner entrega apenas o comprovante sanitizado.

- O comando forçado SSH deve ser instalado com código e política de aprovação sob controle de root, fora do checkout operacional. A conta autenticada recebe somente uma operação de exportação, executada com ambiente limpo e tempo limitado. A política expira e vincula run, SHA, fingerprint e os IDs revisados por papel. O comando solicita um único papel da política e entrega somente bytes de imagem. O workflow protegido verifica a main e o CI antes de usar a chave restrita.

- Um workflow manual na main deve usar o ambiente protegido e o mesmo grupo de exclusão das operações de publicação. Antes da conexão, deve vincular os três runs de evidência ao CI aprovado do SHA atual e ao fingerprint revisado. Usar a chave exclusiva do ensaio somente na etapa de recebimento. A publicação do workflow se limita ao comprovante sanitizado do smoke após a execução sintética.

## Risks / Trade-offs

O ensaio não justifica aplicar a migration ou liberar tráfego. Nenhum comando para executar a promoção em produção integra esta change.

A verificação de proveniência pela API vincula os IDs declarados ao workflow correto e à main atual. Ela complementa a conferência dos arquivos obtidos pelo canal protegido. A main pode avançar entre revisão e uso, caso em que é preciso renovar a evidência vinculada ao SHA antes de qualquer ação.

O smoke preliminar aceita somente os IDs Linux ARM64 do inventário e a imagem migrate aprovada. Ele cria uma rede Docker interna única no runner hospedado do GitHub, migra um banco sintético inicialmente no schema 0138 e consulta as tabelas afetadas com a API e o worker anteriores. Também confere os binários de web e Nginx. Esse smoke tem resultado próprio e não satisfaz as provas de saúde, login ou troca e restauração do proxy exigidas para liberar a reversão.
