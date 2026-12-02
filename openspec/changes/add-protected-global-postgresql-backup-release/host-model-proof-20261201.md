# Prova de modelos no host — 01/12/2026

## Autorização e escopo

O proprietário autorizou prosseguir com a prova contra o runtime atual, sem instalar modelos. Worktree preservada em C:/codex-data/worktrees/b1-model-adoption-local-20261201, branch codex/b1-host-model-proof-20261201. Base funcional main e7ff07f3163c52999c78bf8cccad0e872273524e, com CI pós-merge 46754449290 aprovado. A branch também conserva d07f367f, fechamento documental da PR #471. A coleta usou o host clearbudget-vnic já conhecido, chave do host validada e credencial existente consumida pelo SSH sem leitura/exposição de conteúdo. OpenSpec atualizado e validado antes da execução.

Código transitório enviado via stdin, executado com python3 -B em memória. Docker fixado no socket Unix local. Apenas inspect, image inspect e compose config por stdin, env-file /dev/null, ambiente mínimo e diretório fixo. Não houve gravação no host, instalação de módulo/modelo, criação/parada de recurso, deploy/migration, escrita de Env/TOTP, leitura de dados de clientes ou alterações em terceiros. stdout/stderr internos capturados; nenhuma configuração privada saiu do host. A saída sanitizada contém fingerprints de objetos completos, IDs técnicos, versão e status.

## Limitação reproduzida e correção local

A primeira prova com blobs exatos da main aprovada (bridge SHA-256 0cc35dd9b95a3b4aef52fc3e984ecc4cb68fd4c1a85f9710b1778f461ed7bc31, runtime 8e9d55838860efd0bdd2c24ce27d89c3b5112b3872e51247b074895c0a62314f) recusou os quatro consumers em adoption_host_option_unsupported, antes de resolver Compose. Diagnóstico por nomes de campos permitidos pelo AST do tradutor mostrou somente MemorySwap não vazio; em todos os quatro Memory positivo, MemorySwap igual ao dobro de Memory, sem swap ilimitado. Config/HostConfig/Mounts/NetworkSettings permaneceram iguais antes/depois dessas leituras.

O contrato Docker documenta memswap_limit como total de memória+swap e a omissão com memória positiva como total de duas vezes a memória: https://docs.docker.com/reference/compose-file/container-spec/#memswap_limit. O tradutor foi corrigido localmente para preservar o limite exato explicitamente; a prova compara esse campo e o fingerprint semântico o inclui. Não se ignora MemorySwap nem se altera o host para obter aprovação. Quantidades inválidas/booleanas/negativas diferentes de -1 e total positivo menor que memória são recusados. Pins bridge→executor→wrapper foram recalculados. MemorySwappiness e demais opções não suportadas continuam recusadas.

## Resultado real com candidata local — ainda não integrada

Fonte da prova transitória SHA-256 a39179242a6a6987fe7f0a1d7bd2504d27ee296dd16177cbc325b4c976dddeba. Código bridge candidato SHA-256 0fa47bc32d6b7dc2761b047b27e14fffa723d5f7675933a165726b482fbb5f6b; runtime permanece 8e9d55838860efd0bdd2c24ce27d89c3b5112b3872e51247b074895c0a62314f. A fonte foi lida dos arquivos locais revisados/testados, não tratada como blob aprovado da main. Não foi instalada no host. Prova final em 2026-12-01T22:24:57.630601+00:00, Compose do host 5.6.1.

Os quatro IDs de container/imagem do inventário writer-runtime-inventory-20261201.md foram revalidados, incluindo projeto markina-gallery, Running e Health=healthy. Cada proposta foi traduzida, resolvida pelo Compose real e confrontada com o inspect; novo inspect após resolução demonstrou fingerprint completo estável e saúde/identidade preservadas. Valores sensíveis permaneceram em memória. Todas as quatro propostas retornaram compose_resolution=verified, runtime_rechecked=true, status=review_required, installation=not_performed.

| Serviço | Runtime SHA-256 (Config/HostConfig/Mounts/NetworkSettings) | Modelo resolvido SHA-256 |
| --- | --- | --- |
| preview-adjustment-worker | ea2e5738bd9f90031315d4f05895ccddf2aba455229594c5f67545f94ccbbf7b | 426ae484be3ea7de5885aa0e9e9fe15187962448860aab5600cf9771157390c8 |
| face-search-worker | 871188864b6aea3fc61569a096da77cc5e70325f32ce44f0bb5336a8a11769e6 | 5d088c9a24c3e4818dd755a03eb68c4b901973c18b3fcdf592bbb8aacdb08cd9 |
| face-index-worker | b8600ab95cd011f66e39624c2d6fe3d7f5c1d3cbfc1d586df5b4b46dda87e456 | 6fae5f99582696be7bd777cee9385bb925d6426a19ca35d447e3c0d4fef50e14 |
| face-maintenance-worker | 6e1bafeb1e54e776e9b8475a965a7fa9e1f1959ab0536601893389627ea26fb9 | 1ee5e50bd8959f82695d826d101d3d2dc31118a2e7853cad43defc8d32470cbc |

Esses fingerprints incluem NetworkSettings e não devem ser confundidos com os fingerprints Config/HostConfig/Mounts do diagnóstico anterior. A prova é observação do instante, sem lock operacional/quiescência. Não afirma que os modelos históricos declarados passaram: são propostas novas geradas em memória a partir do runtime.

## Validação local e continuidade

Seis módulos dirigidos (adoption B1/runtime B1/adoção API-web/bridge/artifact wrapper/preflight support) passaram: 221 testes, 20 skips dependentes de Linux/root/ambiente específico e 191 subtestes, 8,57 s. O módulo adoption foi repetido após acrescentar MemorySwap aos seis roundtrips Compose locais: 65 testes passaram. Os resultados anteriores continuam aplicáveis porque a última alteração mudou somente a fixture desses seis casos e as suas expectativas. Ruff passou; bash -n dos dois scripts de pin e diff-check passaram. Não há mudança frontend/banco/dependências. A revisão de segredos e CI da candidata continuam gates de publicação; não presumir que a prova remota substitui CI.

As tasks 11.1/11.2 foram cumpridas com código candidato explicitamente identificado; 11.3 depende do fechamento do recorte. A tarefa 6.4 permanece aberta: falta adoção protegida/revisão/instalação dos modelos e vínculo ao plano aprovado, contrato de drenagem/sessões, compatibilidade dos consumidores com schema expandido e backup recuperável/custódia. Não criar operador mutável nem mudar env/configuração por esta evidência. O próximo passo operacional precisará revalidar fingerprints e autorização específica. Carteira finita do proprietário e hotfixes integrados seguem obrigatórios na publicação.

## Gate CI e fechamento do recorte

PR https://github.com/conradodeita/markina-gallery/pull/472, HEAD `5ffc8ea3fa345d22eaa6578dadad1333fbb24105`, base main `e7ff07f3163c52999c78bf8cccad0e872273524e`. Run https://github.com/conradodeita/markina-gallery/actions/runs/46759750144 concluiu completed/success, sem checks pendentes ou com falha. O proprietário informou verde após interromper a espera; a consulta confirmou o SHA exato. PR retirada de draft para revisão; estava MERGEABLE/CLEAN. As tasks 11.1–11.3 estão concluídas, sem fechar 6.4 ou autorização operacional.

Notas pós-CI e tasks preservadas localmente, sem novo push para manter o HEAD aprovado. Incorporar no próximo passo autorizado. Merge #472 não realizado nem autorizado nesta etapa; nenhum modelo instalado.

## Integração autorizada — PR #472

Em 01/12/2026 o proprietário autorizou o merge. Imediatamente antes, a PR permanecia OPEN/MERGEABLE/CLEAN, sem draft, com HEAD `5ffc8ea3fa345d22eaa6578dadad1333fbb24105`, base `e7ff07f3163c52999c78bf8cccad0e872273524e` e nenhum check pendente ou com falha. Merge executado com match-head-commit, preservando branches: `1bf4bb49afc02aac8dae30ffe5c54a7bc751644f`, mergedAt `2026-12-01T22:50:14Z`. GitHub confirmou MERGED e origin/main foi atualizado por fetch; notas posteriores ao CI conservadas na branch de fechamento, sem descarte de arquivos.

CI pós-merge da main ainda a confirmar após o intervalo combinado de cerca de 20 minutos, seguido de cinco minutos se necessário, salvo informação nova do proprietário. Nenhum modelo foi instalado ou aplicado no servidor; permanecem os gates de adoção protegida, autorização operacional, drenagem/quiescência, compatibilidade/schema e backup recuperável/custódia. O merge não fecha 6.4.

Confirmação pós-merge: run https://github.com/conradodeita/markina-gallery/actions/runs/46763879011 concluiu completed/success no SHA main `1bf4bb49afc02aac8dae30ffe5c54a7bc751644f`, sem jobs pendentes ou com falha. O proprietário informou CI verde após interromper a espera; a consulta confirmou o SHA e o resultado, sem acompanhamento em tempo real. Integração e verificação pós-merge da PR #472 concluídas; evidência documental preservada na branch de fechamento. Não houve instalação de modelos nem alteração dos gates operacionais de 6.4.
