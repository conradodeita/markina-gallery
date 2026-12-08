## Context

Uma observação somente leitura confirmou que a conta proprietária ativa já tinha a foto referenciada e o arquivo no volume de produção. O endpoint público de marca da entrada direta devolvia `login_photo_url: null`. O resolvedor de marca atual exige sessão ou convite. Em produção existe uma única conta ativa, sem endereço canônico próprio.

## Decisions

- Usar `tenant_for_host` para a foto sem sessão ou convite, com o valor de `Host` que o proxy existente encaminha. O resolvedor aceita endereço canônico ativo ou a origem HTTPS configurada do único tenant legado. Host desconhecido, reservado, fechado ou ambíguo mantém a resposta técnica.
- No payload anônimo, acrescentar somente a URL da foto. O endpoint de imagem aplica a mesma resolução. Convite explicitamente informado e não reconhecido mantém a resposta neutra. Outros ativos e dados continuam sujeitos à marca contextual existente.
- Servir a foto gravada no namespace do tenant e preservar `Cache-Control: private, no-store` para a imagem e a configuração. A troca passa a aparecer ao reabrir ou recarregar a entrada elegível, usando o arquivo já salvo.
- Preservar a media query entregue. Este hotfix é somente API e opera no schema 0135.
