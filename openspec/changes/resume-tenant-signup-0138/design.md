## Context

A publicação 49145727983 verificou o backup e a expansão, ativou a API candidata e encerrou com erro genérico. O Nginx registrou 200 na raiz e 499 na sonda de saúde nesse intervalo. Isso delimita a falha observada, sem confirmar por que a resposta não chegou. A recuperação 49147236348 encerrou com `recovered_verified`, schema 0138 e cadastro fechado. A API, a web e os cinco workers voltaram às imagens anteriores e estavam saudáveis após a recuperação.

## Decisions

1. Propor uma execução específica vinculada a um novo inventário, à aprovação da operação, ao journal anterior encerrado e à revisão 0138 fechada. O journal anterior continua preservado. A nova execução deve confirmar a API, a web, os workers, o manifesto, o backup e a compatibilidade exigida antes de alterar os serviços. A publicação não repete DDL e a recuperação mantém a revisão expandida.
2. Reproduzir a falha de verificação com dados sintéticos. A sonda deve admitir falhas transitórias de transporte ou prontidão dentro de prazo finito, identificar o ponto de falha de forma sanitizada e exigir sucesso local e público, além da comprovação de cadastro fechado. Divergências de identidade, schema ou autorização continuam sendo recusadas.
3. Revisar como vincular os artefatos já ensaiados à nova operação. O `builder_binding` atual inclui blobs do executor. Uma alteração nesses blobs invalidaria o manifesto sob o validador atual. A proposta é conferir o manifesto e os blobs que o produziram na revisão original integrada e vincular separadamente a revisão executora e sua CI. Desenho revisado e aprovado pelo proprietário. O executor usa a revisão original fixa e o hash exato do manifesto publicado. Confere que a revisão executora descende da revisão original e mantém verificação independente da CI integrada. O ensaio deve cobrir o novo fluxo operacional usando as mesmas imagens quando a proveniência puder ser comprovada.

## Risks / Trade-offs

Uma checagem transitória pode prolongar a janela de troca até o limite definido. Tratar divergências operacionais como transitórias reduziria as garantias de publicação. Alterar a identidade da evidência exigiria renovar apenas as provas afetadas. O ambiente ARM64 e os artefatos permanecem disponíveis.
