# Plano de preparo protegido dos interruptores faciais

## Preparo confirmado

Execução `48537517680` concluída com prepared_verified e manifesto `16e186b714cd984a51fad9a5b0c60f03123369c5482410b1eb9940b50aa94596`. Nenhuma imagem foi ativada. Próxima etapa: inventário final `48539584345`, sujeito à revisão protegida, e apresentação do `publication-plan.md` ao proprietário. As seções seguintes preservam os snapshots anteriores; a autorização de preparo não autoriza expansão ou troca de serviços.

## Nova tentativa com referências separadas — 10/12/2026

[Inventário 48537023467](https://github.com/conradodeita/markina-gallery/actions/runs/48537023467) aprovado em `3ed3b3d1994f6dade74855ce044e07a070059a55`; main reconferida sem avanço e CI push `48532714289` verde. Fingerprint atual `e55756c4ac182adf8199e6a51c3741d0840a7c953289cddbbfabb0526f7428d4`. Nenhum fingerprint antigo será reutilizado.

API/web permanecem com os mesmos IDs, imagens, configuração e estado; serviços exigidos saudáveis, schema 0135, backup com o mesmo binding. Hash dos 91 peers igual ao inventário diagnóstico `48526751686`. A amostra tem 11 jobs queued e nenhum processing, zero esperas no tenant e 113.097.588.736 bytes livres. Esses valores não substituem a revalidação no instante da execução.

Referências desta revisão: `pyp-facial-photo-0136-api:a5afe4a7c166844be395d167cbe0c8aa18c974d7-3ed3b3d1994f6dade74855ce044e07a070059a55` e o papel `web` com o mesmo sufixo. Ambas estão ausentes. As imagens nas referências legadas continuam presentes e serão preservadas integralmente; não serão adotadas, apagadas, sobrescritas ou ativadas.

Encaminhar somente `prepare`, `release=approval` iguais ao fingerprint atual, no escopo já autorizado pelo proprietário: criar/verificar candidatos com os mesmos limites de preparo e sem parar/sinalizar/trocar serviços, executar Alembic ou alterar preferências/configuração. A revisão do environment production vincula a operação ao SHA/fingerprint atuais; não autoaprovar. Se qualquer identidade/estado divergir, recusar com o diagnóstico validado, sem afrouxar a comparação. A origem histórica da divergência anterior não é declarada resolvida; o novo inventário aprovado estabelece a referência atual.

Os detalhes abaixo preservam a sequência e os planos anteriores. A publicação continua dependendo de backup verificável, novo inventário, plano de pausa/recuperação e autorização próprios, após conclusão do preparo.

## Inventário confirmado

[Execução 48459055876](https://github.com/conradodeita/markina-gallery/actions/runs/48459055876), operação `inventory`, concluída com sucesso após revisão do ambiente protegido. SHA de suporte/main `2bb20ac7b80abac48c57e440a5358c9615f26185`; CI push `48454777487` aprovada. A consulta à main no início desta conferência não encontrou avanço.

Fingerprint apresentado: `d3e9ac134c19fcc251dbd208e158f6598252aa50a5186a40d5aa49a2672a4d0a`.

| Item | Observação do inventário |
| --- | --- |
| Aplicação | `https://markina.pickyourpic.com.br`, entrada `127.0.0.1:8080` |
| Schema | `20261207_0135` |
| API | Contêiner `a032fdc1b503`, imagem `c09054ad7618`, saudável |
| Web | Contêiner `97c3377098a6`, imagem `eb2dd415e427`, saudável e correspondente ao pin de publicação anterior |
| Consumidores e serviços exigidos | Seleção de runtime aprovada: worker geral, busca, manutenção, indexação e ajuste de prévias em execução e saudáveis |
| Fora da troca de API/web | 91 contêineres vinculados pelo hash de peers, incluindo serviços da aplicação e outros projetos; não representa 91 serviços ativos |
| Atividade facial agregada | 1 job em processamento, 33 queued; os tipos de job não foram separados, portanto esses números não significam somente buscas |
| Espera no tenant | Zero locks aguardando na observação |
| Disco livre | 113.968.881.664 bytes, aproximadamente 106,1 GiB |

São observações pontuais, não garantias sobre o instante seguinte. O executor revalida identidades e fingerprint antes do preparo. Progresso normal das filas não altera o fingerprint; mudança de imagem, configuração, serviço ou schema o invalida.

## Ação proposta e limite da autorização

Solicitar autorização exclusivamente para a operação `prepare`, na mesma main, com `release` e `approval` iguais ao fingerprint acima. Não despachar essa operação antes da aprovação do proprietário; a revisão do environment `production` também permanece obrigatória. Se o inventário tiver mudado, a operação deve recusar e exigir nova conferência.

O preparo cria imagens e processos descartáveis próprios: overlay dos três arquivos revisados na API e pacote operacional, compilação da web a partir da imagem Node/OS exata e lockfile versionado, comparação das camadas, configuração, pacotes, modelos, fontes e imports. Não copia dados de clientes nem executa inferência ou busca real.

Limites dos processos de preparo: compilador web com 1 CPU/2 GiB, sem swap adicional, 256 PIDs e diretório temporário próprio; probes com 0,5 CPU/512 MiB. Folga mínima exigida: 8 GiB. A compilação npm usa rede para o lockfile; montagem final e probes são sem rede. Os limites/configuração dos serviços ativos não são alterados. O código recusa divergência de runtime, sem instalar dependências novas na API ou alterar modelos.

O job facial em processamento e todos os demais jobs/filas permanecem com os mesmos consumidores. O preparo não para, recria ou sinaliza API, web ou workers; não aplica Alembic nem altera preferências, credenciais, portas, proxy, DNS, volumes ou infraestrutura de terceiros. As únicas escritas operacionais são artefatos e estado privados desta preparação, além dos objetos transitórios próprios. A carga adicional é limitada, mas ainda depende da janela/revisão do proprietário.

## Próximos gates

Após o preparo aprovado, conferir seu recibo e obter novo inventário para vincular os candidatos às identidades reais. Somente então apresentar a expansão `0136`, backup verificável, eventual pausa de API/web e recuperação para autorização operacional específica de publicação. Aprovar o preparo não autoriza migration, troca ou recuperação.

## Status

Inventário diagnóstico posterior `48526751686` passou e confirmou duas imagens candidatas nas tags legadas, sem manifesto e sem ativação em API/web. Há correção local das referências por revisão de suporte e checagem antecipada de vagas, com testes registrados em `validation.md`; não integrada nem executada no servidor. O fingerprint e as referências da execução anterior não autorizam automaticamente novo preparo. A origem histórica da mudança no hash dos peers permanece sem identificação individual.

Atualização em 10/12/2026: execução 48460572148 concluída com failure; recibo `tenant_facial_photo_0136_inventory_changed`. Nenhuma publicação foi executada, mas o log não permite afirmar se imagens candidatas parciais foram criadas. Repetição bloqueada até diagnóstico, inspeção somente leitura e revisão dos efeitos. A descrição seguinte preserva o checkpoint anterior, quando a execução ainda aguardava aprovação.

Inventário verificado e preparo autorizado expressamente pelo proprietário neste chat após apresentação deste plano. Encaminhada a [execução 48460572148](https://github.com/conradodeita/markina-gallery/actions/runs/48460572148), operação `prepare`, SHA `2bb20ac7b80abac48c57e440a5358c9615f26185`, com release/approval iguais ao fingerprint acima. Job verify aprovado; execute em waiting, aguardando revisão humana do environment production, sem temporizador. Nenhum preparo remoto foi executado até essa conferência. Expansão e troca não estão autorizadas.

Main preservada para manter válidos SHA e fingerprint. Checkpoint documental local, sem push ou integração enquanto isso invalidaria a execução pendente.
