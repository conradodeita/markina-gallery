# Pré-voo da publicação protegida do upload MPO

## Revisões e autorização

O PR #525 está no SHA `d1bbe618f188613f38d6b02e040cfd6b094869f0`, baseado na main `78fce3769620805d0e80309d3f1a66d85646231b`. A autorização humana cobre integrar e publicar o PR após o CI verde, colocando o indexador antes da API e da web. A produção permanece com o produto `3b96ddb5`. A preparação desta rota não aprova outro change nem alterações de banco, pesos, portas ou infraestrutura compartilhada.

## Inventário somente leitura

- Oracle ARM64, revisão PostgreSQL única `20261207_0135`; site `https://markina.pickyourpic.com.br`; proxy saudável em `127.0.0.1:8080`, com resposta 200 no healthcheck.
- API `18cf34b0af01`, imagem `1ed4c4396c94`; web `1a41061393ae`, imagem `6eb90ea2a0ba`; indexação `21b815eb4c74`, imagem `53acd670e8ca`. Os três serviços estavam saudáveis e o indexador não publica portas. Revalidar identidades completas, configuração efetiva e filas no momento da publicação.
- A consulta agregada encontrou zero trabalhos de indexação elegíveis ou em processamento no momento da inspeção. O indexador original recebeu verificação somente leitura de YuNet e SFace com sucesso. Nenhuma foto real foi usada nos ensaios.
- A definição Compose histórica do indexador resolve outros serviços e não corresponde à imagem e ao ambiente do container ativo. Conservar o modelo efetivo derivado do contêiner ativo.

## Compatibilidade comprovada localmente

As fontes ativas de `app/facial/provider.py` e `app/facial/lifecycle.py` correspondem por SHA-256 aos blobs de `78fce376` com CRLF. A fonte ativa de `app/media.py` corresponde ao blob de `cc5ebe16` com CRLF. Em diretório temporário, os hunks exatos do PR foram aplicados à combinação conferida. Passaram os dois testes sintéticos de leitura do quadro primário no provedor e do ciclo de vida em alta resolução, com Pillow 13.0.0. Este ensaio prova a compatibilidade do código na combinação testada. Ainda é necessária a prova do candidato ARM64 e do modelo de execução.

## Bloqueio e rota de publicação

O CI do PR valida a construção ARM64 e não exporta um candidato do indexador. O fluxo de API/web comum está vinculado ao schema `20261113_0126`. O fluxo protegido da foto de login exige começar em `20261204_0134` e publica backup e migração. O fluxo facial histórico trabalha em outro schema e seu conjunto de papéis não inclui uma troca isolada do indexador. O classificador atual retorna `protected` para o PR: o merge validado não aciona esses fluxos automaticamente.

- Após o CI do PR, integrar o SHA autorizado e comprovar o CI de push da main. Selar os candidatos da API e da web ARM64 no mesmo SHA de produto. Um workflow de suporte pode consumir os artefatos de API e web da etapa de build existente quando a revisão e o diff de produto forem exatamente os mesmos.
- Preparar o candidato do indexador a partir da imagem ativa verificada, com os hunks aprovados dos três arquivos da fonte e comprovando as camadas de base, dependências, modelos e pesos. Verificar JPEG simples, MPO de câmera e recusa de MPO multiquadro em execução efêmera sem rede e sem volumes reais.
- Usar um perfil protegido próprio de schema `0135` sem backup/migração ligados a esta troca, mantendo o lock de produção, artefatos por hash, modelo efetivo por papel, journal, review protegido e inventário dos peers. Reaproveitar `prepare_writer_model_adoption` e `resolve_writer_model_adoption` para o indexador. As allowlists existentes de carteira, login e API/web herdadas ficam no respectivo escopo.
- Drenar apenas o indexador com o SIGTERM cooperativo. Confirmar a saída voluntária, as leases e o estado da fila antes de usar o candidato. Reter o container e a imagem originais. Provar configuração, saúde, boot, pesos e ausência de reinícios no candidato antes de admitir o novo formato pela API.
- Fazer a troca protegida da API e da web, preservando os originais. Conferir HTTP interno e HTTPS público, schema, software e modelos do indexador e a identidade dos serviços vizinhos. Planejar a verificação do primeiro upload e da cobrança com dados de teste no ambiente autorizado.
- Em caso de rollback após admitir MPO, restaurar a admissão anterior pela API primeiro. Manter o indexador compatível até concluir ou preservar com segurança os trabalhos MPO já recebidos.

A publicação aguarda a validação de um perfil compatível com esse conjunto de papéis e a evidência do CI. Nenhuma ação de escrita foi executada no servidor para este pré-voo.
