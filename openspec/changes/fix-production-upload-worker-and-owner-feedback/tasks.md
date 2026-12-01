## 1. Diagnóstico e recuperação

- [x] 1.1 Confirmar acessos, inventário e reprodução sem duplicar lote; identificar fila parada e causa do encerramento.
- [x] 1.2 Recuperar exclusivamente worker original com política de reinício reversível; comprovar retomada da fila.
- [x] 1.3 Corrigir gates API e ordem/transação do gerador comprovadamente envolvidos nos ciclos; validar concorrência/encerramento/replay sobre bytes implantados, sem publicar código de desenvolvimento.
- [ ] 1.4 Publicar somente imagens derivadas da API e worker geral, preservar baselines/rollback e comprovar estabilidade durante o upload.

## 2. Feedback de créditos

- [x] 2.1 Comprovar fonte da web implantada e preparar patch mínimo com teste de regressão, lint, typecheck e build.
- [x] 2.2 Publicar somente artefato web corrigido com imagem anterior e rollback preservados.

- [x] 2.3 Corrigir contagem final do editor com sucesso parcial/erro de fechamento, testar regressões, validar lint/typecheck/build e publicar somente web com rollback.

## 3. Validação e entrega

- [ ] 3.1 Confirmar lote integral, fontes, processamento, contagens e ausência de duplicação; validar navegador e servidor.
- [ ] 3.2 Confirmar mensagem ilimitada única e serviços saudáveis; revisar diff, registrar versão, evidência e rollback e preservar commit isolado para incorporação posterior.

Estado: terceira correção final publicada em API daf398d3 e worker e2942aa8, incluindo cadastro e segunda fase da escrita. Saúde e configuração efetiva comprovadas; 1.4 permanece pendente da estabilidade em upload real. 14 testes PostgreSQL, 56 testes locais de mídia/transação e 5 testes do operador passaram. Lote anterior de 240 foi excluído pelo proprietário após falhas; não recuperar automaticamente. Próximo lote depende da seleção humana, sem validação integral presumida. Limitações das fixtures dentro da imagem e rollback detalhados em validation.md.

Checkpoint posterior: primeiro lote real de 241 terminou integralmente, com 241 disponíveis/ajustadas/indexadas, 964 derivados verificados e zero duplicações. Porém ocorreram dois deadlocks recuperados no worker geral, portanto 1.4 e estabilidade final permanecem pendentes. O proprietário pediu verificar somente esse primeiro lote e aguardar novo pedido para verificar o segundo; não acompanhar nem intervir no segundo upload automaticamente.
> Reconciliação SaaS em 01/12/2026: este documento preserva evidência histórica do hotfix, sem significar publicação do novo candidato. O porte sobre 39c32662 é acompanhado em `reconcile-production-hotfixes-into-saas/validation.md`; gates operacionais pendentes abaixo continuam pendentes. A política posterior de proprietário finite tem precedência, conforme dependência documentada nessa change.
