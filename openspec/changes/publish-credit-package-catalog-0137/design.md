# Design

## Context

A [CI da main](https://github.com/conradodeita/markina-gallery/actions/runs/48919299927) passou no SHA do merge. O último [recibo de produção conferido](https://github.com/conradodeita/markina-gallery/actions/runs/48866364067) registra schema 0136, entrada histórica `127.0.0.1:8080` e aplicação em `markina.pickyourpic.com.br`. Esses dados serão reconfirmados no inventário autorizado.

## Decisions

1. Reutilizar lock, identidade de candidatos, manifestos vinculados e journal onde compatíveis. Manter os contratos dos publicadores históricos. O novo canal só deverá aceitar o elo 0136 → 0137 e o delta API/web autorizado.
2. Ensaio com PostgreSQL descartável e binários representativos da origem e do destino. Provar que API e consumidores anteriores operam com as três colunas opcionais e que o catálogo legado permanece disponível. Se a compatibilidade falhar, interromper a proposta de expansão com serviços ativos e revisar o impacto com o proprietário.
3. Preparar candidatos antes da janela. Conferir backup consistente, aplicar DDL transacional com timeouts explícitos e ensaiados, trocar API e web e validar schema, HTTPS, saúde e identidade dos outros serviços. Informar ao proprietário a possível pausa de API/web e os limites medidos.
4. Preservar os contêineres anteriores. Caso a expansão conclua e a troca falhe, planejar a recuperação do par compatível, preservando schema e dados. Exigir inventário e autorização específicos para executar a recuperação.

## Risks / Trade-offs

O DDL pode disputar locks com leitura ou edição do catálogo. Testar contenção sintética e recusar a operação antes da troca se o prazo vencer. A prova de compatibilidade e a aprovação da expansão com serviços ativos precedem qualquer execução.
