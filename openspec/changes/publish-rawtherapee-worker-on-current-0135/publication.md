# Publicar o worker dedicado de ajustes

A publicação afeta somente o serviço `markina-gallery-preview-adjustment-worker-1`, sem porta publicada, com rede interna existente, volume de derivados, 0,5 CPU, 768 MiB e limite de 64 processos. O proxy existente atende `https://markina.pickyourpic.com.br` via `127.0.0.1:8080`. API, web, banco, indexador facial e worker geral permanecem ativos. Há uma pausa no consumo da fila de ajustes entre a saída graciosa do contêiner atual e a entrada da imagem candidata.

1. Integrar a correção e confirmar o CI da revisão de suporte na `main`. Executar `preview-adjustment-0135-artifact.yml`; registrar o build e o fingerprint do manifesto com a validação ARM64 de RawTherapee 5.13.
2. No canal protegido `preview-adjustment-0135-publication.yml`, informar o SHA de produto `0a1eb1d2c6337405e6f332b2c5a0d0bed9843910` e o mesmo `build_run_id` em todas as operações. Importar com `operation=stage`, `release=none` e `approval` igual ao fingerprint do manifesto. Executar o inventário com `operation=inventory`, `release=none` e `approval=none`.
3. Apresentar o inventário e confirmar com o fotógrafo o fim do upload. Somente após essa confirmação e a autorização de produção, abrir `operation=publish` com `release` e `approval` iguais ao fingerprint do inventário. O job aguarda revisão do ambiente protegido e revalida o estado sob lock. Procurar `published_verified` no recibo.
4. Em falha, inventariar efeitos com `recovery-inventory`, o fingerprint da publicação em `release` e `approval=none`. Usar `recover` somente com autorização correspondente ao novo fingerprint de recuperação. O contêiner original e os registros ficam preservados.

A retomada dos ajustes de **Encerramento 2026** é uma ação posterior à publicação. Os ajustes podem reutilizar as prévias convencionais. A recuperação da foto cujo envio já foi debitado e ficou pendente na fila facial é uma operação própria.

## Reconciliação do inventário de produção

Em 08/12/2026, o [build ARM64](https://github.com/conradodeita/markina-gallery/actions/runs/48114860338) passou com RawTherapee 5.13 no limite do worker. O [estágio](https://github.com/conradodeita/markina-gallery/actions/runs/48115698920) confirmou a importação pelo fingerprint `38bb1e317db8d78b505cb7af9034f88101b7714b4b153a316d6f4966a81c2ffb`.

O [inventário](https://github.com/conradodeita/markina-gallery/actions/runs/48116354439) recusou o modelo porque o Compose herdou o locale da sessão SSH no campo que deveria permanecer sem valor. Reproduzimos a recusa com o código publicado em uma checagem somente leitura. Na mesma checagem, isolando o locale do processo que resolve o modelo, a comparação passou para o candidato no schema 0135. Essa checagem não substitui o recibo oficial do inventário.

A correção usa a configuração original e exclui apenas o locale herdado na invocação do Compose. A imagem já importada pode ser usada novamente após a integração do ajuste e o CI verde. A troca continua condicionada à confirmação de fim do upload e à aprovação do inventário protegido.
