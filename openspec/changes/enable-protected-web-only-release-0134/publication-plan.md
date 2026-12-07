# Janela web-only — 07/12/2026

## Evidência de main e fonte

CI main `47796376267` confirmada `completed/success` para
`4cef2186cbe361de0266ad67171b87c96c390f3c`; main remota no mesmo SHA.
Produto e suporte desta janela usarão essa revisão atual. Árvore frontend
`d530c46c9c7fdf1a70509cfa90ce4783b01bbc67`, idêntica ao produto do PR #517
(`5aa169b3`). `git diff 5aa169b3 4cef2186 -- frontend backend docker` vazio.

Primeira preparação `47800917002`, produto `5aa169b3`, recusada no gate
`sha_nao_e_main_atual`: o verificador existente admite somente a main atual,
inclusive quando chamado para produto/suporte. Não houve build/host nessa
tentativa. Não enfraquecer o verificador: selecionar main atual já aprovada e
com árvores de produto idênticas. Novo build: `47801069477`.

## Inventário sem mutação

SSH reconfirmou web e API running/healthy com mesmos IDs e imagens registrados
em `validation.md`. Espaço livre no filesystem de `/tmp` e `/var/lib/docker`:
116.185.752 KiB (43% usado). Configuração efetiva de nginx em
`/etc/nginx/conf.d/default.conf` com SHA-256
`0ab727b84f86e6a0d2b637ef7079ab1202296de4a53b9a6c9185a971a5be6c01`, igual
ao blob da main: resolver Docker com TTL 10s e proxy web por variável. Não
recarregar nem reiniciar proxy.

## Impacto e gates

Host `clearbudget-vnic`, projeto `markina-gallery`, endereço
`https://markina.pickyourpic.com.br` e listener `127.0.0.1:8080`; sem portas,
DNS, certificados ou configurações novas. Stage apenas importa imagem validada
em tag isolada e comprova todos os contêineres preservados. Publicação posterior
substitui exclusivamente `markina-gallery-web-1`, com possível interrupção breve
de HTTP e original retido por ID. API, carteira, banco, workers, proxy, dados e
terceiros permanecem fora dos efeitos autorizados.

Build não acessa host. Stage, inventário, publicação e recuperação exigem revisão
do proprietário no environment `production`, conferida no host; não substituir
essa revisão por aprovação automática com credenciais do proprietário.
Fingerprint real será obtido do artifact verificado e do inventário atual.
Até aqui somente observação em produção, sem alterações de serviço ou imagem.

## Artifact pronto

Build `47801069477` concluído com sucesso. Artifact ID `16052270226` baixado
e verificado localmente pelo contrato (ARM64, uma imagem/tag, arquivo/hash,
configuração). Arquivo: 81.491.346 bytes; SHA-256
`142f1d64e717c26c316254d8402f9e7026e1737243cbaed26e79bb94a9c720a1`.
Imagem: `sha256:d1ff93f225ed93a67a85106ae2a0bd9b3c8908e402546ac70245ad4011499ac3`.
Tag: `pyp-web-stage:4cef2186cbe361de0266ad67171b87c96c390f3c`.
Fingerprint do manifesto para stage:
`c05afc540412b473ee04d3b971e293b89bda9fe6b35c19a929f28e470ef932bb`.
Cópia operacional local em `C:/codex-data/temp/web-only-release-0134-47801069477`,
fora do Git. Stage solicitado com esses IDs e fingerprint; exige revisão humana
no environment production antes do acesso do job ao host. Nenhum serviço foi
substituído. Task 3.2 permanece pendente.

Stage run `47801674946`: verify aprovado; execute `waiting`; API de pending
deployments confirma environment `production` e revisor `conradodeita`.
Próximo passo depende dessa revisão humana na interface do GitHub. Não aprovar
por API usando a sessão do proprietário. Após liberação, conferir resultado
`staged_verified` antes de solicitar inventário/publicação.

Inventário posteriormente aprovado pelo proprietário, mas run `47801897299`
falhou no gate de projeto: corrigir conforme diagnóstico em `validation.md`.
Não houve troca de serviço. Não publicar com o gate ignorado ou fingerprint
inventado. Após integração da correção e CI main, usar a revisão atual (o
verificador exige main atual para todos os papéis), preparar artifact com ela
e repetir inventário protegido; o frontend permanece inalterado.

## Stage aprovado e concluído

Proprietário informou aprovação; run `47801674946` terminou com sucesso e
`staged_verified`, fingerprint de artifact exatamente
`c05afc540412b473ee04d3b971e293b89bda9fe6b35c19a929f28e470ef932bb`.
A importação validou preservação de todos os contêineres. Main reconfirmada em
`4cef2186`. Nenhum serviço trocado.

Inventário solicitado no run `47801897299`, produto/suporte `4cef2186`, build
`47801069477`, release/approval `none`. É somente leitura, mas a política deste
workflow exige revisão production para todo job no host; aguardar o proprietário
sem aprovar em seu nome. Publicação ainda não solicitada.
