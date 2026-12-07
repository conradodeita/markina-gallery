# Publicação protegida somente web — perfil 0134

Canal manual `.github/workflows/production-web-only-release.yml`, exclusivo para
mudanças de frontend sem alterações de dependências, configuração, backend ou Docker.
O canal histórico `deploy-prod-web.sh` permanece histórico; não adaptar seus pins.

## Inventário e impacto

Projeto `markina-gallery`, host `clearbudget-vnic`, checkout `/opt/markina-gallery`
preservado. Único serviço substituível: `markina-gallery-web-1`. A operação não
executa SQL, migrations, conversão da carteira, Compose up/down, reload do proxy,
limpeza, alteração de env/secrets, DNS ou certificados. Endereço existente:
`https://markina.pickyourpic.com.br`, proxy `127.0.0.1:8080`; nenhuma porta nova.
Pode haver breve indisponibilidade HTTP durante a troca da web. Demais contêineres,
incluindo terceiros, devem manter IDs, imagens, configuração, início, estado e saúde.

## Sequência

1. Confirmar autorização específica da janela, main atual, CI push/main verde do
   suporte e produto, e identidade da web/API atualmente saudáveis. A fonte da
   web é obtida da imagem em runtime, nunca do checkout legado.
2. Despachar `build`, `product_sha` completo, `build_run_id=0`, `release=none`,
   `approval=none`. Runner ARM64 constrói a web do produto e publica artifact
   `web-only-<produto>-<run>`, com arquivo gzip e manifesto. Registrar ID do run e
   artifact fingerprint do summary. Build não acessa Oracle nem recebe secrets SSH.
3. Despachar `stage`, mesmo produto, `build_run_id` do build, `release=none`,
   `approval` igual ao hash do manifesto. Revisar environment `production`.
   Host verifica CI, run, revisão do proprietário, fonte, tamanho/hash/metadata
   ARM64 antes de importar somente a tag isolada `pyp-web-stage:<produto>`.
   Lock comum impede corrida e inventário comprova contêineres inalterados.
4. Despachar `inventory`, mesmo produto/build, ambos fingerprints `none`, revisar
   `production`. Inventário não carrega imagem, cria lock ou grava estado; summary
   mostra plano sanitizado e fingerprint do runtime/configuração/peers/artifact.
5. Apresentar inventário e impacto da janela. Despachar `publish` com `release` e
   `approval` iguais ao fingerprint aprovado; revisar `production`. Revalidar
   sob lock antes de parar web. Original permanece retido por ID; candidata passa
   healthcheck e HTTP público/local `/` e `/api/health`. Exigir `published_verified`.

Sem autorização/revisão protegida ou CI exato, parar. Nunca usar token de outro
canal, enfraquecer environment ou disparar publicação API/web como atalho. Nenhum
recibo histórico é sobrescrito. Estado novo em `/var/lib/markina-gallery/web-only-0134`
(0700, journals 0600), sem imprimir env, mounts, tokens ou respostas privadas.

## Falha e recuperação

Não repetir publicação com journal existente nem iniciar outra enquanto houver
tentativa pendente. `refused` após efeito exige inventário; não supor ausência de
mutação. Não há rollback silencioso.

Despachar `recovery-inventory` com o `release` original e `approval=none`, mesmo
produto/build; revisar `production`. Revisar o fingerprint de recuperação e
despachar `recover`, com `approval` próprio, diferente da publicação original.
O gate vincula journal, configuração, estado e IDs conhecidos. Criação tentada
sem ID confirmado ou nome ocupado por terceiro bloqueia compensação automática.

Recuperação para exatamente o contêiner original, sem banco ou API. Candidata
é parada e retida, nunca removida; o prefixo interno legado de abandono da
primitiva é `pyp-wallet-abandoned-web-<fingerprint>`. Exigir `recovered_verified`,
saúde/HTTP e peers preservados. Não apagar originais, imagens, journals ou artifacts
nesta janela. Para futura publicação da carteira, a candidata deve preservar a
fonte de produto com os quatro ajustes do PR #517, já integrados na main.
