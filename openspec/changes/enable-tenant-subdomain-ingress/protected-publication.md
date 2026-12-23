## Publicação protegida do ingresso após a correção do HTTP 403

O caminho automático para API/web não classifica a alteração como um release menor. O publicador do cadastro fixa a transição para 0138, o manifesto anterior e o conjunto antigo de alterações. A correção SHALL usar um perfil próprio vinculado à CI da main e ao runtime 0138 saudável. O perfil MUST NOT ampliar os escopos dos publicadores existentes ou exportar imagens de produção para artefatos públicos.

A primeira fase SHALL confirmar a imagem API ativa e os quatro blobs originais, preparar localmente no Oracle uma imagem ARM64 sobre essa base e verificar a alteração apenas dos quatro módulos Python. O candidato SHALL passar por ensaio com banco sintético isolado, incluindo a operação protegida no Host correto, rejeição cruzada e cadastro fechado. O relatório SHALL vincular a prova à imagem exata.

Após aprovação do fingerprint operacional, a fase da API SHALL usar o lock comum e preservar o container e a imagem originais para recuperação. A troca SHALL preservar o PostgreSQL e os workers, manter a expansão 0138 existente e não alterar web, variáveis, credenciais ou DNS. O proxy interno SHALL validar a configuração e recarregar graciosamente para resolver o destino atualizado. O portal, markina, saúde local e HTTPS e o fechamento do cadastro SHALL ser verificados antes e depois.

A fase da rota HTTPS SHALL exigir uma verificação do candidato com TLS no ambiente isolado e só instalar a configuração comercial depois de validar a API publicada. O NPM SHALL continuar atendendo os hosts explícitos na porta 443. A rota dos tenants encaminha apenas ao ingresso atual na porta 80 da rede npm-network. A reversão da rota SHALL retirar somente o arquivo novo e recarregar o proxy após nginx -t. Nenhum tenant real será promovido como parte desta operação.

### Sequência protegida

O workflow `tenant-wildcard-api-publication.yml` vincula o executor à main, à CI verde do produto d940445c e à aprovação do ambiente production. Primeiro executar `inventory`. Depois executar `prepare` com o fingerprint retornado. A preparação confirma a sobreposição de quatro módulos, camadas, dependências e permissões, e relê a prova exata de TLS e isolamento da API candidata no Oracle. A imagem fica no Oracle. Os containers, a configuração e a rede do ensaio ficam preservados para diagnóstico.

Depois do preparo, executar novo `inventory` e vincular a aprovação de `publish` ao novo fingerprint, que inclui a prova da imagem. Uma troca malsucedida tenta restaurar a API anterior sob a mesma trava e registra a verificação. Em caso de interrupção do processo, consultar o journal privado antes de repetir a operação.

A rota comercial é uma operação posterior. O OpenResty ativo inclui `/data/nginx/custom/http_top.conf` e esse arquivo estava ausente no inventário. A instalação pode usar esse ponto de inclusão dedicado sem sobrescrever o vhost da sonda ou a configuração do portal. Conferir novamente o caminho e o certificado imediatamente antes da escrita.


### Evidência do candidato

A CI 51343806805 da main concluiu verde para d940445cca11045e2fc16136ce5f6bd6c57a7f86. A preparação nativa no Oracle confirmou a imagem ARM64 sha256:3c5de3036b08be654e6a37a3077ed6b6f267b8191cee2c7a58d665717e87625f e isolou a mudança aos quatro módulos. O ensaio executou essa imagem exata, a web vigente e o mesmo OpenResty de produção, em rede interna e com tenants e banco sintéticos. Passaram TLS, precedência das rotas explícitas, rejeição dos hosts indisponíveis, sessão host-only, negativa cruzada A/B, operação administrativa na própria origem e cadastro fechado. O recibo no Oracle tem SHA-256 b409c02d4497466a0e771f92688bdd6515ab0f406c204f7f144d21e730c3d5b1. O perfil relê o recibo privado e a imagem exata para reutilizar a prova sem repetir o ensaio.

### Ativação operacional

A publicação protegida 51365011483 confirmou a API ARM64 3c5de3036b08 e reteve a API anterior. A configuração comercial foi instalada somente em `/data/nginx/custom/http_top.conf`, SHA-256 `8ceb0cc4279c939ad92abadf4afaa0a4c5c913f4df871802847454637ff1c26a`. A validação e o reload gracioso do Nginx passaram. A reversão retira esse arquivo exclusivo, valida a configuração e recarrega o mesmo proxy.

Após a ativação, a sonda desconhecida negociou TLS com o wildcard e retornou HTTP 403. O portal e o healthcheck de markina retornaram HTTP 200, e os certificados dos hosts explícitos foram preservados. O endpoint de configuração pública retornou HTTP 404 e o singleton de cadastro no banco estava desativado. A leitura operacional encontrou somente o tenant ativo e pronto já existente em markina, sem hostname reservado elegível para teste individual. O ensaio com dois tenants sintéticos permanece como evidência de isolamento, sem promoção de hostname real.

### Sonda de hostname reservado

Com autorização do proprietário, o provisionador offline criou a conta sintética `ab25556d-3ab1-4c76-ab7a-d276c758df2a`, com carteira finita e sem créditos adicionados pela operação. O serviço de reserva registrou `wildcard-acceptance-20261223.pickyourpic.com.br` como `reserved`. A consulta somente leitura confirmou a negativa no resolvedor de ingresso, e a sonda HTTPS retornou HTTP 403. Portal e saúde de markina retornaram HTTP 200. A configuração pública respondeu HTTP 404 e o controle de cadastro permaneceu desativado. Essa evidência cobre a negativa de ingresso para hostname reservado. A promoção individual e o aceite operacional completo permanecem pendentes.

### Aceite após a promoção individual

A promoção de `wildcard-acceptance-20261223.pickyourpic.com.br` foi confirmada no banco com o tenant ativo, estado `ready` e resolução exata no ingresso. A auditoria `tenant.host_ready` registrou sucesso em 23/12/2026 às 16h55 UTC e o SHA-256 versionado `529859187ed3ba541782af4487f4074938c88c8f8d99a89a7e147df6cc5904d2`. O endereço e seu endpoint de saúde retornaram HTTP 200 com TLS válido. O host desconhecido retornou HTTP 403. O portal e markina retornaram HTTP 200, e o cadastro público continuou desativado no banco e com HTTP 404 na configuração pública. O tenant e o laboratório foram preservados. A checagem pública pós-promoção não incluiu login autenticado nem retorno individual.

### Suspensão e limpeza autorizada

A auditoria do Console do Proprietário registrou a suspensão do tenant sintético com sucesso às 17h15 UTC de 23/12/2026. Após a suspensão, o hostname respondeu HTTP 403 com TLS válido. Portal e saúde de markina responderam HTTP 200. O cadastro permaneceu desativado no banco e a configuração pública respondeu HTTP 404. Foram removidos somente os seis contêineres parados e as duas redes identificadas pelo rótulo do ensaio. A conta suspensa, a VM, os recibos e a auditoria foram preservados.
