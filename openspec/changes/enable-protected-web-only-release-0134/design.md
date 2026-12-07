# Design

## Context

Ver proposal.md. A web operacional não é representada pelo checkout legado `492c141c`. A troca recente usou modelagem fiel do runtime e journal por ID; essas primitivas já existem em `owner_wallet_release_docker.py`, `owner_wallet_release_stage.py` e `owner_wallet_release_journal.py`. O novo adaptador é exclusivo da web e não usa programa/fingerprint/estado privado da carteira.

## Goals / Non-Goals

**Goals:** fonte de produto separada de suporte, artifact ARM64, inventário e aprovação vinculados, troca e recuperação só de web. **Non-Goals:** atualizar API, consultar carteira ou dados de clientes, executar migration, recriar proxy, provisionar credenciais, limpar Docker ou substituir o canal da carteira.

## Decisions

1. Workflow manual em main, CI do suporte e do produto obrigatórias. Build em runner ARM64; imagem com tag exclusiva `pyp-web-stage:<product-sha>`, labels de revisão/target e manifesto com hash/tamanho do arquivo, ID e configuração. O host só carrega imagem verificada; não constrói nem instala dependências.
2. Inventário read-only resolve o contêiner operacional `markina-gallery-web-1`, fonte por label, CI/fonte ancestral e árvore `backend`/`docker` inalteradas no produto. Registra identidade/configuração/início/estado de todos os outros contêineres por digest, sem expor env/mounts. Fingerprint vincula todo esse snapshot ao artifact/run. Nenhum acesso SQL, foto, sessão de cliente ou envio real.
3. Publicação é manual, exige environment `production`, revisão do proprietário conferida no host e fingerprint atual. Novo bootstrap lê apenas módulos fixos da main por SHA e mantém o checkout legado intacto. O artifact é transportado por stdin com tamanho/hash limitados, sem credencial persistida. Não alterar wrappers, `.env`, secrets ou authorized_keys.
4. Sob o lock comum existente, revalidar origem/peers/artifact. Reusar `prepare_replacement`/`WalletDockerEffects` estritamente com papel `web`, nomes próprios retidos e `ReleaseJournal` em diretório próprio 0700/arquivos 0600. A primitiva recebe parâmetro opcional de marcador, mantendo o padrão da carteira e seus testes; o adaptador web usa `io.pickyourpic.web-only.release`, preservando o marcador anterior da carteira. A comparação semântica projeta o valor anterior desse marcador quando existe. Fingerprint inclui perfil `web-only-0134-v1` e aprovação própria. Registrar intenção e IDs antes de cada efeito; não repetir tentativa com journal existente. A recuperação preserva o prefixo interno de abandono da primitiva, com fingerprint próprio, sem autoridade sobre API.
5. Saúde da candidata, HTTP local/público e preservação integral dos peers fecham a publicação. Aguardar re-resolução Docker no proxy web existente, sem reload/restart. Falha não dispara compensação silenciosa. Recovery-inventory usa journal e IDs conhecidos, rejeita criação sem ID confirmado e ocupante estranho; recuperação aprovada separadamente restaura exatamente o contêiner original retido. Nenhum downgrade ou restore de banco.
6. No build, exigir diferença de produto limitada a frontend/docs/specs desde a fonte ativa e proibir alteração de Dockerfile/lockfile/configuração do frontend nesse perfil inicial. Novos perfis de dependências permanecem fora de escopo. Aprovação e CI do suporte não substituem a prova das imagens de produto.

7. `stage` é uma etapa protegida separada, anterior ao inventário, para importar o artifact verificado sob lock comum. Exige fingerprint do manifesto e aprovação production; recusa tag existente divergente e comprova todos os contêineres inalterados. `inventory` não importa imagens nem cria estado/lock. Build valida a base histórica `c20d1b32`; host revalida a fonte realmente ativa, incluindo ancestralidade. A comparação de produto considera árvores `frontend`, `backend` e `docker`; diferenças de scripts/workflows pertencem ao suporte aprovado separado e não entram na imagem web.

## Risks / Trade-offs

Diagnóstico do inventário `47801897299`: a web saudável tem projeto
`markina-gallery-app-54decb99848c77d4f55ccf3908da45a8`, gerado pelo canal anterior.
O gate web-only fixava incorretamente `markina-gallery`. Corrigir dentro desta
change para as identidades já admitidas pela ponte: projeto legado exato ou
`markina-gallery-app-<32 hex>`, mantendo nome operacional e serviço web exatos.
Não renomear/recriar o projeto: label original permanece na configuração vinculada
ao fingerprint e a modelagem preserva seu valor. Mensagem de identidade será
separada de saúde. Fonte, modelo Compose, HTTP, lifecycle e peers foram provados
em diagnóstico somente leitura; a falha isolada é a suposição de projeto.

- Recriar web pode interromper brevemente HTTP → declarar impacto e manter original por ID; limitar timeout e não tocar peers.
- Nova identidade web não deve ser confundida com recibo histórico → journal e diretório próprios, rejeição de drift; futuros inventários partem do runtime real.
- Origem/configuração muda durante build → repetir fingerprint sob lock antes de parar a web.
- Estado de criação incerto → recusar recuperação automática sem ID comprovado; preservar journal para intervenção.
- Evitar refactor amplo: usar as primitivas existentes sem modificar o executor da carteira. Testar só contratos operacionais afetados e ensaio sintético da web, reutilizando provas válidas dos quatro ajustes de produto.
