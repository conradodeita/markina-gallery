# Pré-publicação isolada do hotfix

## Estado observado

Leituras técnicas via SSH em 06/12/2026, sem consulta a fotos, clientes, pedidos, credenciais ou conteúdo do banco:

- Projeto Compose: `markina-gallery`; API e web saudáveis na revisão `d59ad96610cae503a5f6b9fc2ccca6ba903cdf71`.
- API: imagem `sha256:c35aa4d7fe904334fa860efabf72ca1b323ac6f2c1d05ada06cb9850d82e3380`.
- Web: imagem `sha256:fd6e50d9e91c085e8e26736afa45bf6bceb92c39b18a2f7cf4dfd15fb73d4a05`.
- Nginx: binding `127.0.0.1:8080`; origem prevista pelo canal `https://markina.pickyourpic.com.br`. Sem novas portas, subdomínios, DNS ou certificados.
- Workers de aplicação/ajuste, três faciais, PostgreSQL, Redis e Evolution existentes saudáveis no inventário nominal. Nenhum serviço alterado ou reiniciado.
- Checkout remoto em `492c141c` não identifica a revisão das imagens. Schema 0134 foi informado na abertura; não reconsultado nesta etapa. Não tratar o schema histórico 0126 do manifesto do canal comum como inventário atual.

## Escopo proposto e impacto

O hotfix em si muda somente projeção do resumo e escolha de tamanho de prévia na API, além da UI da Visão geral. Não requer migration, backfill, reprocessamento de imagens ou dados reais. Código de worker e configuração não mudaram pelo hotfix.

Qualquer publicação futura precisa reutilizar o canal protegido compatível com o estado real, preparar SHA/bundle/digests/programa próprios e revalidar capacidade, schema, escritores, lock, configuração e rollback. Nenhum fingerprint de inventário anterior autoriza essa janela. Atualização de API pode interromper brevemente requisições; não prometer indisponibilidade zero. Impacto zero refere-se à preservação de dados e recursos de terceiros.

Preservar originais, pedidos, ledger, volumes, redes, proxy e serviços de terceiros. Não alterar `.env`, chaves ou credenciais. Não executar restore do banco ativo, conversão da carteira, migrations ou limpeza. Preservar imagens/recibos da produção saudável; rollback exige prova de compatibilidade com o schema e estado financeiro vigentes, sem downgrade nem reversão de ledger.

## Ordem coordenada e gate atual

A main contém entregas da carteira finita e da proteção de restore. Publicar seu bundle completo também publicaria esse código; o proprietário pediu publicação independente. Fonte selecionada para as imagens: `8a65f1a1561aa106f2f6adc5e6b899dd76cf579c`, sem a carteira. O chat de origem confirmou a ordem e bloqueou o bundle `41844a14`/fingerprint antigo para a publicação posterior, exigindo reconstrução com capas e origem atualizada.

O job `overview-covers-app-bundle` na branch `codex/prepare-overview-covers-app-bundle` prepara somente artefato, em ARM64 nativo, sem `environment` ou segredo operacional. Fonte, árvore, CI, base publicada e código das imagens são conferidos. Não altera serviços, não copia banco/mídias e não publica carteira.

O classificador é `protected`; o canal comum fixa schema 0126 e o pós-B1 fixa transição 0133→0134. Nenhum deles será forçado no runtime 0134 atual. O executor 0134 em preparação no chat da carteira (`218107b1`) tem primitivas reutilizáveis, mas workflow/perfil/origem/alvo/programa particulares. A publicação do hotfix depende de perfil próprio validado e recuperação vinculada ao hotfix, com suporte integrado/revisado. Esse é o gate técnico remanescente; não basta construir o bundle nem autoriza executar o perfil da carteira com constantes substituídas.

Antes da janela: fechar inventário atual e recibos de recovery no canal apropriado; apresentar SHA, digests, fingerprint, serviços e impacto exatos. A autorização do proprietário cobre preparar a publicação independente e a coordenação; não remove os gates técnicos, revisão de produção ou o dever de preservar schema/carteira. Nenhuma mutation no Oracle executada por este hotfix.
